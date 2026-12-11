/**
 * Deterministic Double-Clap Transient DSP Engine & Calibration Analyzer.
 *
 * Works identically in:
 *  - Browser Web Audio (AudioWorklet with sample-index clock or AnalyserNode fallback)
 *  - Node.js synthetic PCM unit test suites
 *
 * Features computed per frame:
 *  1. RMS amplitude & Peak amplitude
 *  2. Crest factor (peak / rms) — separates sharp impulses from steady speech/fan noise
 *  3. High-frequency sample-to-sample onset flux
 *  4. Adaptive exponential noise floor (updated only on quiet frames)
 *  5. Bounded attack/decay duration check (rejects sustained speech/music/clipping)
 *  6. Echo debounce + inter-clap pair timing window + wake cooldown + sequence monotonic guard
 */

export interface ClapDetectorConfig {
  sensitivity: number; // 0.1 (strict) .. 1.0 (sensitive)
  minClapIntervalMs: number; // default 150ms
  maxClapIntervalMs: number; // default 750ms
  cooldownMs: number; // default 2000ms
  debounceMs: number; // default 120ms
  maxTransientDurationMs: number; // default 135ms
  minPeakAmplitude: number; // optional calibrated override (default derived from sensitivity)
  sampleRate: number; // default 48000
}

export type ClapInternalState = 'ARMED_IDLE' | 'FIRST_CLAP';

export interface TransientEvent {
  timestampMs: number;
  confidence: number;
  snrDb: number;
  crestFactor: number;
  peak: number;
  durationMs: number;
  accepted: boolean;
  reason: string;
}

export interface ClapFrameOutput {
  rms: number;
  peak: number;
  noiseFloor: number;
  snrDb: number;
  crestFactor: number;
  highFreqRatio: number;
  state: ClapInternalState;
  wakeTriggered: boolean;
  wakeConfidence: number;
  elapsedPairMs: number | null;
  lastRejectionReason: string | null;
  transient: TransientEvent | null;
}

export interface CalibrationPairSample {
  peak: number;
  snrDb: number;
  crestFactor: number;
  durationMs: number;
  gapMs: number | null;
}

export interface CalibrationRecommendation {
  ready: boolean;
  ambientNoiseFloor: number;
  ambientPeakMax: number;
  recommendedSensitivity: number;
  recommendedMinPeak: number;
  recommendedMinIntervalMs: number;
  recommendedMaxIntervalMs: number;
  recommendedMaxDurationMs: number;
  diagnosis: string;
  sampleCount: number;
}

export const DEFAULT_CLAP_CONFIG: ClapDetectorConfig = {
  sensitivity: 0.65,
  minClapIntervalMs: 140,
  maxClapIntervalMs: 750,
  cooldownMs: 2000,
  debounceMs: 115,
  maxTransientDurationMs: 135,
  minPeakAmplitude: 0.018,
  sampleRate: 48000,
};

export function deriveMinPeakFromSensitivity(sensitivity: number): number {
  const s = Math.min(1.0, Math.max(0.1, sensitivity));
  // s=0.1 -> 0.042, s=0.65 -> 0.018, s=1.0 -> 0.008
  return Number(Math.max(0.008, 0.047 - s * 0.039).toFixed(4));
}

export function deriveSnrThresholdDb(sensitivity: number): number {
  const s = Math.min(1.0, Math.max(0.1, sensitivity));
  // s=0.1 -> 18.8 dB, s=0.65 -> 12.2 dB, s=1.0 -> 8.0 dB
  return Number((20.0 - s * 12.0).toFixed(2));
}

export function deriveMinCrestFactor(sensitivity: number): number {
  const s = Math.min(1.0, Math.max(0.1, sensitivity));
  // Tolerate slightly compressed AGC laptop mics at higher sensitivity while rejecting tonal/steady speech
  return s >= 0.75 ? 1.85 : s >= 0.45 ? 2.0 : 2.25;
}

export class DoubleClapDetector {
  private config: ClapDetectorConfig;
  private noiseFloor = 0.004;
  private state: ClapInternalState = 'ARMED_IDLE';
  private firstClapMs: number | null = null;
  private firstClapConfidence = 0;
  private lastTransientMs = -10_000;
  private lastWakeMs = -10_000;
  private lastTimestampMs = -1;
  private lastFrameSeq = -1;
  private activeAttackStartMs: number | null = null;
  private activePeakFrame: { snrDb: number; crestFactor: number; highFreqRatio: number; peak: number } | null = null;
  private gated = false;
  private candidateRejectedSustained = false;
  private sustainedClipFrames = 0;
  private lastRejectionReason: string | null = null;

  constructor(config: Partial<ClapDetectorConfig> = {}) {
    this.config = { ...DEFAULT_CLAP_CONFIG, ...config };
    if (config.minPeakAmplitude === undefined) {
      this.config.minPeakAmplitude = deriveMinPeakFromSensitivity(this.config.sensitivity);
    }
  }

  public updateConfig(partial: Partial<ClapDetectorConfig>): void {
    const next = { ...this.config, ...partial };
    if (partial.sensitivity !== undefined && partial.minPeakAmplitude === undefined) {
      next.minPeakAmplitude = deriveMinPeakFromSensitivity(partial.sensitivity);
    }
    this.config = next;
  }

  public getConfig(): ClapDetectorConfig {
    return { ...this.config };
  }

  public setGated(gated: boolean): void {
    this.gated = gated;
    if (gated) {
      this.activeAttackStartMs = null;
      this.activePeakFrame = null;
      this.candidateRejectedSustained = false;
      this.sustainedClipFrames = 0;
    }
  }

  public isGated(): boolean {
    return this.gated;
  }

  public isInCooldown(timestampMs: number): boolean {
    return timestampMs - this.lastWakeMs < this.config.cooldownMs;
  }

  public reset(resetTimers = false): void {
    this.state = 'ARMED_IDLE';
    this.firstClapMs = null;
    this.firstClapConfidence = 0;
    this.activeAttackStartMs = null;
    this.activePeakFrame = null;
    this.candidateRejectedSustained = false;
    this.sustainedClipFrames = 0;
    if (resetTimers) {
      this.lastTransientMs = -10_000;
      this.lastWakeMs = -10_000;
      this.lastTimestampMs = -1;
      this.lastFrameSeq = -1;
      this.lastRejectionReason = null;
    }
  }

  public getState(): ClapInternalState {
    return this.state;
  }

  public getNoiseFloor(): number {
    return this.noiseFloor;
  }

  public getFirstClapTimestamp(): number | null {
    return this.firstClapMs;
  }

  public getLastRejectionReason(): string | null {
    return this.lastRejectionReason;
  }

  public processFrame(
    samples: Float32Array | number[],
    timestampMs: number,
    frameSeq?: number,
  ): ClapFrameOutput {
    // Reject out-of-order / duplicate frame sequences cleanly
    if (frameSeq !== undefined && frameSeq <= this.lastFrameSeq) {
      return {
        rms: 0,
        peak: 0,
        noiseFloor: this.noiseFloor,
        snrDb: 0,
        crestFactor: 1,
        highFreqRatio: 0,
        state: this.state,
        wakeTriggered: false,
        wakeConfidence: 0,
        elapsedPairMs: null,
        lastRejectionReason: 'duplicate_or_out_of_order_frame',
        transient: null,
      };
    }
    if (frameSeq !== undefined) {
      this.lastFrameSeq = frameSeq;
    }
    const safeTs = this.lastTimestampMs >= 0 && timestampMs <= this.lastTimestampMs
      ? this.lastTimestampMs + (512 / Math.max(8000, this.config.sampleRate)) * 1000
      : timestampMs;
    this.lastTimestampMs = safeTs;

    const n = samples.length || 1;
    let sumSq = 0;
    let peak = 0;
    let flux = 0;
    let prev = samples[0] ?? 0;

    for (let i = 0; i < n; i++) {
      const x = samples[i] ?? 0;
      const ax = Math.abs(x);
      sumSq += x * x;
      if (ax > peak) peak = ax;
      flux += Math.abs(x - prev);
      prev = x;
    }

    const rms = Math.sqrt(sumSq / n);
    const crestFactor = rms > 1e-6 ? peak / rms : 1.0;
    const highFreqRatio = rms > 1e-6 ? (flux / n) / rms : 0;

    // Expire pending first clap cleanly if max window elapsed
    if (this.state === 'FIRST_CLAP' && this.firstClapMs !== null && safeTs - this.firstClapMs > this.config.maxClapIntervalMs) {
      this.state = 'ARMED_IDLE';
      this.firstClapMs = null;
      this.lastRejectionReason = 'first_clap_expired_timeout';
    }

    const snrDb = 20 * Math.log10((rms + 1e-6) / (this.noiseFloor + 1e-6));
    const snrThresholdDb = deriveSnrThresholdDb(this.config.sensitivity);
    const minPeak = this.config.minPeakAmplitude || deriveMinPeakFromSensitivity(this.config.sensitivity);
    const minCrest = deriveMinCrestFactor(this.config.sensitivity);

    // Detect sustained clipping (square wave saturation over multiple frames),
    // while allowing a brief single-clap peak hitting near 1.0 on sensitive mics.
    const frameSaturated = peak >= 0.992 && rms > 0.52;
    if (frameSaturated) {
      this.sustainedClipFrames += 1;
    } else {
      this.sustainedClipFrames = 0;
    }
    const isContinuousClipping = this.sustainedClipFrames >= 3 || (peak >= 0.985 && rms > 0.35 && crestFactor < 2.2);
    const isHighEnergy = !isContinuousClipping && snrDb >= snrThresholdDb && peak >= minPeak;

    let transient: TransientEvent | null = null;
    let wakeTriggered = false;
    let wakeConfidence = 0;
    let elapsedPairMs: number | null = null;

    if (this.gated || safeTs - this.lastWakeMs < this.config.cooldownMs) {
      this.lastRejectionReason = this.gated ? 'mic_gated_during_speech_or_hidden_tab' : 'post_wake_cooldown_active';
      if (!isHighEnergy) {
        this.noiseFloor = Math.max(0.001, 0.96 * this.noiseFloor + 0.04 * rms);
      }
      return {
        rms,
        peak,
        noiseFloor: this.noiseFloor,
        snrDb: Number(snrDb.toFixed(1)),
        crestFactor: Number(crestFactor.toFixed(2)),
        highFreqRatio: Number(highFreqRatio.toFixed(2)),
        state: this.state,
        wakeTriggered: false,
        wakeConfidence: 0,
        elapsedPairMs: null,
        lastRejectionReason: this.lastRejectionReason,
        transient: null,
      };
    }

    if (isContinuousClipping) {
      this.activeAttackStartMs = null;
      this.activePeakFrame = null;
      this.candidateRejectedSustained = false;
      this.lastRejectionReason = 'clipped_input_rejected';
      transient = {
        timestampMs: safeTs,
        confidence: 0,
        snrDb: Number(snrDb.toFixed(1)),
        crestFactor: Number(crestFactor.toFixed(2)),
        peak: Number(peak.toFixed(3)),
        durationMs: 0,
        accepted: false,
        reason: 'clipped_input_rejected',
      };
    } else if (isHighEnergy) {
      if (this.activeAttackStartMs === null) {
        this.activeAttackStartMs = safeTs;
        this.candidateRejectedSustained = false;
        this.activePeakFrame = { snrDb, crestFactor, highFreqRatio, peak };
      } else {
        if (this.activePeakFrame) {
          this.activePeakFrame.snrDb = Math.max(this.activePeakFrame.snrDb, snrDb);
          this.activePeakFrame.crestFactor = Math.max(this.activePeakFrame.crestFactor, crestFactor);
          this.activePeakFrame.highFreqRatio = Math.max(this.activePeakFrame.highFreqRatio, highFreqRatio);
          this.activePeakFrame.peak = Math.max(this.activePeakFrame.peak, peak);
        }
        if (safeTs - this.activeAttackStartMs > this.config.maxTransientDurationMs) {
          this.candidateRejectedSustained = true;
        }
      }
    } else {
      // Diagnostic reason when a noticeable spike missed peak or SNR gate
      if (this.activeAttackStartMs === null && crestFactor >= 2.3 && snrDb >= 6.0 && peak > this.noiseFloor * 2) {
        if (peak < minPeak) {
          this.lastRejectionReason = `peak_too_quiet (${peak.toFixed(3)} < ${minPeak.toFixed(3)})`;
        } else if (snrDb < snrThresholdDb) {
          this.lastRejectionReason = `low_snr (${snrDb.toFixed(1)}dB < ${snrThresholdDb.toFixed(1)}dB)`;
        }
      }

      if (this.activeAttackStartMs !== null && this.activePeakFrame) {
        const eventTs = this.activeAttackStartMs;
        const pf = this.activePeakFrame;
        const durationMs = Math.max(0, Math.round(safeTs - eventTs));
        this.activeAttackStartMs = null;
        this.activePeakFrame = null;

        if (this.candidateRejectedSustained || durationMs > this.config.maxTransientDurationMs) {
          this.lastRejectionReason = 'sustained_sound_rejected';
          transient = {
            timestampMs: eventTs,
            confidence: 0.1,
            snrDb: Number(pf.snrDb.toFixed(1)),
            crestFactor: Number(pf.crestFactor.toFixed(2)),
            peak: Number(pf.peak.toFixed(3)),
            durationMs,
            accepted: false,
            reason: 'sustained_sound_rejected',
          };
        } else if (pf.crestFactor < minCrest) {
          this.lastRejectionReason = 'low_crest_factor_rejected';
          transient = {
            timestampMs: eventTs,
            confidence: 0.2,
            snrDb: Number(pf.snrDb.toFixed(1)),
            crestFactor: Number(pf.crestFactor.toFixed(2)),
            peak: Number(pf.peak.toFixed(3)),
            durationMs,
            accepted: false,
            reason: 'low_crest_factor_rejected',
          };
        } else if (eventTs - this.lastTransientMs < this.config.debounceMs) {
          this.lastRejectionReason = 'debounce_echo_ignored';
          transient = {
            timestampMs: eventTs,
            confidence: 0.3,
            snrDb: Number(pf.snrDb.toFixed(1)),
            crestFactor: Number(pf.crestFactor.toFixed(2)),
            peak: Number(pf.peak.toFixed(3)),
            durationMs,
            accepted: false,
            reason: 'debounce_echo_ignored',
          };
        } else {
          this.lastTransientMs = eventTs;
          const conf = Math.min(0.99, Math.max(0.45, 0.45 + (pf.snrDb - snrThresholdDb) * 0.025 + (pf.crestFactor - minCrest) * 0.08));

          if (this.state === 'ARMED_IDLE') {
            this.state = 'FIRST_CLAP';
            this.firstClapMs = eventTs;
            this.firstClapConfidence = conf;
            this.lastRejectionReason = null;
            transient = {
              timestampMs: eventTs,
              confidence: Number(conf.toFixed(2)),
              snrDb: Number(pf.snrDb.toFixed(1)),
              crestFactor: Number(pf.crestFactor.toFixed(2)),
              peak: Number(pf.peak.toFixed(3)),
              durationMs,
              accepted: true,
              reason: 'first_clap_captured',
            };
          } else if (this.state === 'FIRST_CLAP' && this.firstClapMs !== null) {
            const gap = eventTs - this.firstClapMs;
            if (gap < this.config.minClapIntervalMs) {
              this.state = 'ARMED_IDLE';
              this.firstClapMs = null;
              this.lastRejectionReason = 'pair_too_fast';
              transient = {
                timestampMs: eventTs,
                confidence: Number(conf.toFixed(2)),
                snrDb: Number(pf.snrDb.toFixed(1)),
                crestFactor: Number(pf.crestFactor.toFixed(2)),
                peak: Number(pf.peak.toFixed(3)),
                durationMs,
                accepted: false,
                reason: 'pair_too_fast',
              };
            } else if (gap <= this.config.maxClapIntervalMs) {
              elapsedPairMs = Math.round(gap);
              wakeTriggered = true;
              wakeConfidence = Number(((this.firstClapConfidence + conf) / 2).toFixed(2));
              this.lastWakeMs = safeTs;
              this.lastRejectionReason = null;
              this.reset();
              transient = {
                timestampMs: eventTs,
                confidence: Number(conf.toFixed(2)),
                snrDb: Number(pf.snrDb.toFixed(1)),
                crestFactor: Number(pf.crestFactor.toFixed(2)),
                peak: Number(pf.peak.toFixed(3)),
                durationMs,
                accepted: true,
                reason: 'double_clap_wake',
              };
            } else {
              this.firstClapMs = eventTs;
              this.firstClapConfidence = conf;
              this.lastRejectionReason = 'pair_expired_restarted';
              transient = {
                timestampMs: eventTs,
                confidence: Number(conf.toFixed(2)),
                snrDb: Number(pf.snrDb.toFixed(1)),
                crestFactor: Number(pf.crestFactor.toFixed(2)),
                peak: Number(pf.peak.toFixed(3)),
                durationMs,
                accepted: true,
                reason: 'pair_expired_restarted',
              };
            }
          }
        }
        this.candidateRejectedSustained = false;
      }

      // Adaptive noise floor updated only on non-transient quiet frames
      this.noiseFloor = Math.max(0.001, 0.95 * this.noiseFloor + 0.05 * rms);
    }

    return {
      rms,
      peak,
      noiseFloor: this.noiseFloor,
      snrDb: Number(snrDb.toFixed(1)),
      crestFactor: Number(crestFactor.toFixed(2)),
      highFreqRatio: Number(highFreqRatio.toFixed(2)),
      state: this.state,
      wakeTriggered,
      wakeConfidence,
      elapsedPairMs,
      lastRejectionReason: this.lastRejectionReason,
      transient,
    };
  }
}

/**
 * Derive calibrated sensitivity & timing bounds from measured ambient frames + deliberate clap pairs.
 */
export function computeCalibrationRecommendation(
  ambientRmsSamples: number[],
  ambientPeakSamples: number[],
  pairSamples: CalibrationPairSample[],
): CalibrationRecommendation {
  const ambientNoiseFloor = ambientRmsSamples.length
    ? Number((ambientRmsSamples.reduce((a, b) => a + b, 0) / ambientRmsSamples.length).toFixed(4))
    : 0.004;
  const ambientPeakMax = ambientPeakSamples.length
    ? Number(Math.max(...ambientPeakSamples).toFixed(4))
    : 0.01;

  if (pairSamples.length < 2) {
    return {
      ready: false,
      ambientNoiseFloor,
      ambientPeakMax,
      recommendedSensitivity: 0.65,
      recommendedMinPeak: 0.018,
      recommendedMinIntervalMs: 140,
      recommendedMaxIntervalMs: 750,
      recommendedMaxDurationMs: 135,
      diagnosis: pairSamples.length === 0
        ? 'No clap transients detected yet. Try clapping firmly 30-100cm from the microphone.'
        : 'Only one clap sample captured; complete at least 2 deliberate pairs for calibration.',
      sampleCount: pairSamples.length,
    };
  }

  const peaks = pairSamples.map((s) => s.peak).sort((a, b) => a - b);
  const minObservedPeak = peaks[0];
  const recommendedMinPeak = Number(
    Math.min(0.045, Math.max(0.008, Math.max(ambientPeakMax * 1.35, minObservedPeak * 0.55))).toFixed(4),
  );
  // Invert deriveMinPeakFromSensitivity: s ≈ (0.047 - minPeak) / 0.039
  const rawSens = (0.047 - recommendedMinPeak) / 0.039;
  const recommendedSensitivity = Number(Math.min(0.95, Math.max(0.25, rawSens)).toFixed(2));

  const gaps = pairSamples.map((s) => s.gapMs).filter((g): g is number => g !== null && g >= 80 && g <= 1400);
  const minGap = gaps.length ? Math.min(...gaps) : 150;
  const maxGap = gaps.length ? Math.max(...gaps) : 700;
  const durations = pairSamples.map((s) => s.durationMs);
  const maxDur = durations.length ? Math.max(...durations) : 80;

  return {
    ready: true,
    ambientNoiseFloor,
    ambientPeakMax,
    recommendedSensitivity,
    recommendedMinPeak,
    recommendedMinIntervalMs: Math.max(100, Math.min(300, Math.round(minGap * 0.7))),
    recommendedMaxIntervalMs: Math.max(450, Math.min(1150, Math.round(maxGap + 180))),
    recommendedMaxDurationMs: Math.max(95, Math.min(180, Math.round(maxDur + 35))),
    diagnosis: `Calibrated from ${pairSamples.length} transient samples (min peak ${minObservedPeak.toFixed(3)}, ambient floor ${ambientNoiseFloor.toFixed(4)}).`,
    sampleCount: pairSamples.length,
  };
}
