/**
 * Provider abstractions for Speech-to-Text, Text-to-Speech, Continuous Wake-Word,
 * and Optional Realtime Voice.
 * Never assumes browser voice APIs exist; enforces single active recognition instance
 * and clean text-only fallback with honest capability/privacy disclosure.
 */

export interface SpeechToTextProvider {
  readonly id: string;
  isSupported(): boolean;
  startListening(opts: {
    language: string;
    onInterim: (text: string) => void;
    onFinal: (text: string, confidence: number) => void;
    onError: (code: string, message: string) => void;
    onEnd: () => void;
  }): void;
  stopListening(): void;
}

export interface TextToSpeechProvider {
  readonly id: string;
  isSupported(): boolean;
  speak(text: string, opts: { rate: number; language?: string; onStart?: () => void; onEnd?: () => void }): void;
  stop(): void;
}

interface SpeechRecLike {
  lang: string;
  interimResults: boolean;
  continuous: boolean;
  maxAlternatives: number;
  onresult: ((ev: { resultIndex?: number; results: ArrayLike<{ isFinal: boolean; 0: { transcript: string; confidence: number } }> }) => void) | null;
  onerror: ((ev: { error?: string }) => void) | null;
  onend: (() => void) | null;
  start(): void;
  stop(): void;
  abort(): void;
}

function getSpeechRecConstructor(): (new () => SpeechRecLike) | null {
  if (typeof window === 'undefined') return null;
  const w = window as unknown as Record<string, unknown>;
  return (w.SpeechRecognition || w.webkitSpeechRecognition || null) as (new () => SpeechRecLike) | null;
}

export function extractWakeTrailingCommand(transcript: string, wakePhrase = 'hey jarvis'): {
  matched: boolean;
  trailingCommand: string;
} {
  const normalized = (transcript || '').trim();
  const escaped = wakePhrase.trim().replace(/[.*+?^${}()|[\]\\]/g, '\\$&').replace(/\s+/g, '\\s+');
  const re = new RegExp(`(?:^|\\b)(?:${escaped}|ok\\s+jarvis|jarvis)[,\\s:!-]*(.*)$`, 'i');
  const m = normalized.match(re);
  if (!m) return { matched: false, trailingCommand: '' };
  return { matched: true, trailingCommand: (m[1] || '').trim() };
}

export class WebSpeechSTTProvider implements SpeechToTextProvider {
  public readonly id = 'browser_web_speech';
  private recognition: SpeechRecLike | null = null;
  private finalized = false;
  private generation = 0;

  public isSupported(): boolean {
    return getSpeechRecConstructor() !== null;
  }

  public startListening(opts: {
    language: string;
    onInterim: (text: string) => void;
    onFinal: (text: string, confidence: number) => void;
    onError: (code: string, message: string) => void;
    onEnd: () => void;
  }): void {
    const Ctor = getSpeechRecConstructor();
    if (!Ctor) {
      opts.onError('STT_UNSUPPORTED', 'Browser SpeechRecognition is unavailable; continue with text input.');
      opts.onEnd();
      return;
    }

    this.stopListening();
    this.generation += 1;
    const myGen = this.generation;
    this.finalized = false;

    const rec = new Ctor();
    rec.lang = opts.language || 'en-IN';
    rec.interimResults = true;
    rec.continuous = false;
    rec.maxAlternatives = 1;

    rec.onresult = (event) => {
      if (myGen !== this.generation) return;
      let interim = '';
      for (let i = 0; i < event.results.length; i++) {
        const res = event.results[i];
        const txt = res[0]?.transcript || '';
        if (res.isFinal) {
          if (!this.finalized && txt.trim()) {
            this.finalized = true;
            opts.onFinal(txt.trim(), Number(res[0]?.confidence ?? 0.85));
          }
        } else {
          interim += txt;
        }
      }
      if (interim.trim()) opts.onInterim(interim.trim());
    };

    rec.onerror = (ev) => {
      if (myGen !== this.generation) return;
      const code = ev.error || 'STT_ERROR';
      if (code === 'not-allowed') {
        opts.onError('MIC_PERMISSION_DENIED', 'Microphone permission was denied. Enable mic access or continue in text mode.');
      } else if (code === 'service-not-allowed') {
        opts.onError('STT_SERVICE_UNAVAILABLE', 'Browser speech recognition service is unavailable here; continue with text input.');
      } else if (code !== 'aborted') {
        opts.onError(code.toUpperCase(), `Speech recognition issue (${code}).`);
      }
    };

    rec.onend = () => {
      if (myGen !== this.generation) return;
      this.recognition = null;
      opts.onEnd();
    };

    this.recognition = rec;
    try {
      rec.start();
    } catch {
      this.recognition = null;
      opts.onError('STT_START_FAILED', 'Could not start browser speech capture.');
      opts.onEnd();
    }
  }

  public stopListening(): void {
    this.generation += 1;
    if (this.recognition) {
      try {
        this.recognition.abort();
      } catch {}
      this.recognition = null;
    }
  }
}

/**
 * Consented Browser Wake-Word Listener (`Hey Jarvis` / `Jarvis`).
 * Note: Web Speech API routes audio through browser vendor speech services (not offline DSP).
 * Enforces single recognition lock, backoff on recoverable errors, and immediate stop on teardown.
 */
export class WebSpeechWakeWordProvider {
  public readonly id = 'browser_web_speech_wake';
  public readonly statusNote =
    'Uses Web Speech API when armed (not offline on-device keyword spotting; degrades cleanly when unsupported).';
  private recognition: SpeechRecLike | null = null;
  private running = false;
  private restartTimer: ReturnType<typeof setTimeout> | null = null;
  private generation = 0;
  private backoffMs = 450;

  public isSupported(): boolean {
    return getSpeechRecConstructor() !== null;
  }

  public startMonitoring(opts: {
    wakePhrase: string;
    language: string;
    onWake: (trailingCommand: string, confidence: number) => void;
    onStatusChange?: (status: 'listening' | 'restarting' | 'stopped' | 'unsupported' | 'error', detail?: string) => void;
  }): boolean {
    const Ctor = getSpeechRecConstructor();
    if (!Ctor) {
      opts.onStatusChange?.('unsupported', 'Browser lacks SpeechRecognition API for wake word.');
      return false;
    }

    this.stopMonitoring();
    this.running = true;
    this.backoffMs = 450;
    const myGen = this.generation;

    const launchLoop = () => {
      if (!this.running || myGen !== this.generation) return;
      const rec = new Ctor();
      rec.lang = opts.language || 'en-IN';
      rec.interimResults = true;
      rec.continuous = false;
      rec.maxAlternatives = 1;
      let fired = false;

      rec.onresult = (event) => {
        if (!this.running || myGen !== this.generation || fired) return;
        for (let i = 0; i < event.results.length; i++) {
          const res = event.results[i];
          const txt = res[0]?.transcript || '';
          const parsed = extractWakeTrailingCommand(txt, opts.wakePhrase);
          if (parsed.matched && (res.isFinal || parsed.trailingCommand.length === 0)) {
            fired = true;
            this.stopMonitoring();
            opts.onWake(parsed.trailingCommand, Number(res[0]?.confidence ?? 0.85));
            return;
          }
        }
      };

      rec.onerror = (ev) => {
        if (!this.running || myGen !== this.generation) return;
        const code = ev.error || 'wake_error';
        if (code === 'not-allowed' || code === 'service-not-allowed') {
          this.stopMonitoring();
          opts.onStatusChange?.('error', 'Microphone permission denied for wake word.');
          return;
        }
        if (code === 'network' || code === 'audio-capture') {
          this.backoffMs = Math.min(5000, this.backoffMs * 2);
          opts.onStatusChange?.('restarting', `Wake listener retrying after ${code}`);
        }
      };

      rec.onend = () => {
        if (!this.running || myGen !== this.generation || fired) return;
        this.recognition = null;
        opts.onStatusChange?.('restarting');
        this.restartTimer = setTimeout(launchLoop, this.backoffMs);
      };

      this.recognition = rec;
      try {
        rec.start();
        opts.onStatusChange?.('listening');
      } catch {
        this.recognition = null;
        this.restartTimer = setTimeout(launchLoop, 1000);
      }
    };

    launchLoop();
    return true;
  }

  public stopMonitoring(): void {
    this.running = false;
    this.generation += 1;
    if (this.restartTimer !== null) {
      clearTimeout(this.restartTimer);
      this.restartTimer = null;
    }
    if (this.recognition) {
      try {
        this.recognition.abort();
      } catch {}
      this.recognition = null;
    }
  }
}

export class BrowserTTSProvider implements TextToSpeechProvider {
  public readonly id = 'browser_speech_synthesis';
  private generation = 0;
  private guard: ReturnType<typeof setTimeout> | null = null;

  public isSupported(): boolean {
    return typeof window !== 'undefined' && 'speechSynthesis' in window;
  }

  public speak(
    text: string,
    opts: { rate: number; language?: string; onStart?: () => void; onEnd?: () => void },
  ): void {
    if (!this.isSupported() || !text.trim()) {
      opts.onEnd?.();
      return;
    }
    try {
      this.generation += 1;
      if (this.guard) clearTimeout(this.guard);
      const myGen = this.generation;
      window.speechSynthesis.cancel();
      const utt = new SpeechSynthesisUtterance(text);
      utt.rate = Math.min(2.0, Math.max(0.6, opts.rate || 1.05));
      utt.lang = opts.language || 'en-IN';
      let ended = false;
      const finish = () => {
        if (ended || myGen !== this.generation) return;
        ended = true;
        if (this.guard) clearTimeout(this.guard);
        this.guard = null;
        opts.onEnd?.();
      };
      utt.onstart = () => {
        if (myGen === this.generation) opts.onStart?.();
      };
      utt.onend = finish;
      utt.onerror = finish;
      // Guard against Chrome speechSynthesis stalls
      const guardMs = Math.min(18000, Math.max(3000, text.length * 95));
      this.guard = setTimeout(() => {
        if (myGen !== this.generation) return;
        // A timeout is cancellation, never an invented successful audio end.
        window.speechSynthesis.cancel();
        finish();
      }, guardMs);
      window.speechSynthesis.speak(utt);
    } catch {
      opts.onEnd?.();
    }
  }

  public stop(): void {
    this.generation += 1;
    if (this.guard) clearTimeout(this.guard);
    this.guard = null;
    if (this.isSupported()) {
      try {
        window.speechSynthesis.cancel();
      } catch {}
    }
  }
}

/** Play a brief 520Hz/780Hz acknowledgement chime using Web Audio without mic feedback loops. */
export function playAckChime(quietMode: boolean): void {
  if (quietMode || typeof window === 'undefined') return;
  try {
    const AC = window.AudioContext || (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext;
    if (!AC) return;
    const ctx = new AC();
    const osc = ctx.createOscillator();
    const gain = ctx.createGain();
    osc.type = 'sine';
    osc.frequency.setValueAtTime(520, ctx.currentTime);
    osc.frequency.exponentialRampToValueAtTime(780, ctx.currentTime + 0.09);
    gain.gain.setValueAtTime(0.07, ctx.currentTime);
    gain.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + 0.14);
    osc.connect(gain);
    gain.connect(ctx.destination);
    osc.start();
    osc.stop(ctx.currentTime + 0.15);
    setTimeout(() => {
      ctx.close().catch(() => {});
    }, 260);
  } catch {}
}
