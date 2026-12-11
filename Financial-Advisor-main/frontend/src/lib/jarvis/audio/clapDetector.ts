/**
 * Deterministic Double-Clap Transient DSP Engine.
 *
 * Works identically in:
 *  - Browser Web Audio (AudioWorklet / Analyser PCM Float32Array frames)
 *  - Node.js synthetic PCM unit test suites
 *
 * Features computed per frame:
 *  1. RMS amplitude & Peak amplitude
 *  2. Crest factor (peak / rms) — separates sharp impulsive transients from steady speech/fan noise
 *  3. High-frequency sample-to-sample onset flux
 *  4. Adaptive exponential noise floor (updated only on non-transient frames)
 *  5. Duration-decay rejection (sustained loud noise or clipped mic input never count as claps)
 *  6. Debounce window (rejects single-clap room echo) + inter-clap timing window + wake cooldown
 */

export interface ClapDetectorConfig {
  sensitivity: number; // 0.1 (strict) .. 1.0 (sensitive)
  minClapIntervalMs: number; // default 150ms
  maxClapIntervalMs: number; // default 700ms
  cooldownMs: number; // default 2000ms
  debounceMs: number; // default 130ms
  maxTransientDurationMs: number; // default 95ms
  sampleRate: number; // default 48000
}

export type ClapInternalState = 'ARMED_IDLE' | 'FIRST_CLAP';

export interface TransientEvent {
  timestampMs: number;
  confidence: number;
  snrDb: number;
  crestFactor: number;
  accepted: boolean;
  reason: string;
}

export interface ClapFrameOutput {
  rms: number;
  peak: number;
  noiseFloor: number;
  snrDb: number;
  crestFactor: number;
  state: ClapInternalState;
  wakeTriggered: boolean;
  wakeConfidence: number;
  elapsedPairMs: number | null;
  transient: TransientEvent | null;
}

export const DEFAULT_CLAP_CONFIG: ClapDetectorConfig = {
  sensitivity: 0.65,
  minClapIntervalMs: 150,
  maxClapIntervalMs: 700,
  cooldownMs: 2000,
  debounceMs: 130,
  maxTransientDurationMs: 95,
  sampleRate: 48000,
};

export class DoubleClapDetector {
  private config: ClapDetectorConfig;
  private noiseFloor = 0.004;
  private state: ClapInternalState = 'ARMED_IDLE';
  private firstClapMs: number | null = null;
  private firstClapConfidence = 0;
  private lastTransientMs = -10_000;
  private lastWakeMs = -10_000;
  private activeAttackStartMs: number | null = null;
  private activePeakFrame: { snrDb: number; crestFactor: number; highFreqRatio: number; peak: number } | null = null;
  private gated = false;
  private candidateRejectedSustained = false;

  constructor(config: Partial<ClapDetectorConfig> = {}) {
    this.config = { ...DEFAULT_CLAP_CONFIG, ...config };
  }

  public updateConfig(partial: Partial<ClapDetectorConfig>): void {
    this.config = { ...this.config, ...partial };
  }

  public setGated(gated: boolean): void {
    this.gated = gated;
    if (gated) {
      this.activeAttackStartMs = null;
      this.activePeakFrame = null;
    }
  }

  public reset(): void {
    this.state = 'ARMED_IDLE';
    this.firstClapMs = null;
    this.firstClapConfidence = 0;
    this.activeAttackStartMs = null;
    this.activePeakFrame = null;
    this.candidateRejectedSustained = false;
  }

  public getState(): ClapInternalState {
    return this.state;
  }

  public getNoiseFloor(): number {
    return this.noiseFloor;
  }

  public processFrame(samples: Float32Array | number[], timestampMs: number): ClapFrameOutput {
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

    // Expire pending first clap if max window elapsed
    if (this.state === 'FIRST_CLAP' && this.firstClapMs !== null && timestampMs - this.firstClapMs > this.config.maxClapIntervalMs) {
      this.state = 'ARMED_IDLE';
      this.firstClapMs = null;
    }

    const snrDb = 20 * Math.log10((rms + 1e-6) / (this.noiseFloor + 1e-6));
    // Sensitivity 0.1 -> ~19 dB threshold; Sensitivity 1.0 -> ~10 dB threshold
    const snrThresholdDb = 20.0 - this.config.sensitivity * 10.0;
    const isClipping = peak >= 0.985 && rms > 0.35;
    const isHighEnergy = !isClipping && snrDb >= snrThresholdDb && peak >= 0.045;

    let transient: TransientEvent | null = null;
    let wakeTriggered = false;
    let wakeConfidence = 0;
    let elapsedPairMs: number | null = null;

    if (this.gated || timestampMs - this.lastWakeMs < this.config.cooldownMs) {
      // Quietly track noise floor only when ambient is low while gated/cooldown
      if (!isHighEnergy) {
        this.noiseFloor = Math.max(0.001, 0.96 * this.noiseFloor + 0.04 * rms);
      }
      return {
        rms,
        peak,
        noiseFloor: this.noiseFloor,
        snrDb,
        crestFactor,
        state: this.state,
        wakeTriggered: false,
        wakeConfidence: 0,
        elapsedPairMs: null,
        transient: null,
      };
    }

    if (isClipping) {
      this.activeAttackStartMs = null;
      this.activePeakFrame = null;
      this.candidateRejectedSustained = false;
      transient = {
        timestampMs,
        confidence: 0,
        snrDb,
        crestFactor,
        accepted: false,
        reason: 'clipped_input_rejected',
      };
    } else if (isHighEnergy) {
      if (this.activeAttackStartMs === null) {
        this.activeAttackStartMs = timestampMs;
        this.candidateRejectedSustained = false;
        this.activePeakFrame = { snrDb, crestFactor, highFreqRatio, peak };
      } else {
        if (this.activePeakFrame) {
          this.activePeakFrame.snrDb = Math.max(this.activePeakFrame.snrDb, snrDb);
          this.activePeakFrame.crestFactor = Math.max(this.activePeakFrame.crestFactor, crestFactor);
          this.activePeakFrame.highFreqRatio = Math.max(this.activePeakFrame.highFreqRatio, highFreqRatio);
          this.activePeakFrame.peak = Math.max(this.activePeakFrame.peak, peak);
        }
        // Sustained loud sound (speech, music, fan burst) -> reject transient
        if (timestampMs - this.activeAttackStartMs > this.config.maxTransientDurationMs) {
          this.candidateRejectedSustained = true;
        }
      }
    } else {
      // Energy returned below threshold: finalize any pending impulse if short & impulsive
      if (this.activeAttackStartMs !== null && this.activePeakFrame) {
        const eventTs = this.activeAttackStartMs;
        const pf = this.activePeakFrame;
        const durationMs = timestampMs - eventTs;
        this.activeAttackStartMs = null;
        this.activePeakFrame = null;

        if (this.candidateRejectedSustained || durationMs > this.config.maxTransientDurationMs) {
          transient = {
            timestampMs: eventTs,
            confidence: 0.1,
            snrDb: pf.snrDb,
            crestFactor: pf.crestFactor,
            accepted: false,
            reason: 'sustained_sound_rejected',
          };
        } else if (pf.crestFactor < 2.2) {
          transient = {
            timestampMs: eventTs,
            confidence: 0.2,
            snrDb: pf.snrDb,
            crestFactor: pf.crestFactor,
            accepted: false,
            reason: 'low_crest_factor_rejected',
          };
        } else if (eventTs - this.lastTransientMs < this.config.debounceMs) {
          transient = {
            timestampMs: eventTs,
            confidence: 0.3,
            snrDb: pf.snrDb,
            crestFactor: pf.crestFactor,
            accepted: false,
            reason: 'debounce_echo_ignored',
          };
        } else {
          this.lastTransientMs = eventTs;
          const conf = Math.min(0.99, Math.max(0.45, 0.45 + (pf.snrDb - snrThresholdDb) * 0.025 + (pf.crestFactor - 2.2) * 0.08));

          if (this.state === 'ARMED_IDLE') {
            this.state = 'FIRST_CLAP';
            this.firstClapMs = eventTs;
            this.firstClapConfidence = conf;
            transient = {
              timestampMs: eventTs,
              confidence: Number(conf.toFixed(2)),
              snrDb: Number(pf.snrDb.toFixed(1)),
              crestFactor: Number(pf.crestFactor.toFixed(2)),
              accepted: true,
              reason: 'first_clap_captured',
            };
          } else if (this.state === 'FIRST_CLAP' && this.firstClapMs !== null) {
            const gap = eventTs - this.firstClapMs;
            if (gap < this.config.minClapIntervalMs) {
              // Too fast (flutter / double bounce) -> reject pair & reset
              this.state = 'ARMED_IDLE';
              this.firstClapMs = null;
              transient = {
                timestampMs: eventTs,
                confidence: Number(conf.toFixed(2)),
                snrDb: Number(pf.snrDb.toFixed(1)),
                crestFactor: Number(pf.crestFactor.toFixed(2)),
                accepted: false,
                reason: 'pair_too_fast',
              };
            } else if (gap <= this.config.maxClapIntervalMs) {
              elapsedPairMs = Math.round(gap);
              wakeTriggered = true;
              wakeConfidence = Number(((this.firstClapConfidence + conf) / 2).toFixed(2));
              this.lastWakeMs = timestampMs;
              this.reset();
              transient = {
                timestampMs: eventTs,
                confidence: Number(conf.toFixed(2)),
                snrDb: Number(pf.snrDb.toFixed(1)),
                crestFactor: Number(pf.crestFactor.toFixed(2)),
                accepted: true,
                reason: 'double_clap_wake',
              };
            } else {
              // Pair too slow -> treat this transient as a new FIRST_CLAP
              this.firstClapMs = eventTs;
              this.firstClapConfidence = conf;
              transient = {
                timestampMs: eventTs,
                confidence: Number(conf.toFixed(2)),
                snrDb: Number(pf.snrDb.toFixed(1)),
                crestFactor: Number(pf.crestFactor.toFixed(2)),
                accepted: true,
                reason: 'pair_expired_restarted',
              };
            }
          }
        }
        this.candidateRejectedSustained = false;
      }

      // Update adaptive noise floor during quiet frames
      this.noiseFloor = Math.max(0.001, 0.95 * this.noiseFloor + 0.05 * rms);
    }

    return {
      rms,
      peak,
      noiseFloor: this.noiseFloor,
      snrDb: Number(snrDb.toFixed(1)),
      crestFactor: Number(crestFactor.toFixed(2)),
      state: this.state,
      wakeTriggered,
      wakeConfidence,
      elapsedPairMs,
      transient,
    };
  }
}
