/**
 * Provider abstractions for Speech-to-Text, Text-to-Speech, Wake-Word, and Realtime Voice.
 * Never assumes browser voice APIs exist; always provides clean text fallback & capability checks.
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
  speak(text: string, opts: { rate: number; onStart?: () => void; onEnd?: () => void }): void;
  stop(): void;
}

export interface WakeWordProvider {
  readonly id: string;
  isSupported(): boolean;
  statusNote: string;
}

interface SpeechRecLike {
  lang: string;
  interimResults: boolean;
  continuous: boolean;
  maxAlternatives: number;
  onresult: ((ev: { results: ArrayLike<{ isFinal: boolean; 0: { transcript: string; confidence: number } }> }) => void) | null;
  onerror: ((ev: { error?: string }) => void) | null;
  onend: (() => void) | null;
  start(): void;
  stop(): void;
  abort(): void;
}

export class WebSpeechSTTProvider implements SpeechToTextProvider {
  public readonly id = 'browser_web_speech';
  private recognition: SpeechRecLike | null = null;
  private finalized = false;

  private getConstructor(): (new () => SpeechRecLike) | null {
    if (typeof window === 'undefined') return null;
    const w = window as unknown as Record<string, unknown>;
    return (w.SpeechRecognition || w.webkitSpeechRecognition || null) as (new () => SpeechRecLike) | null;
  }

  public isSupported(): boolean {
    return this.getConstructor() !== null;
  }

  public startListening(opts: {
    language: string;
    onInterim: (text: string) => void;
    onFinal: (text: string, confidence: number) => void;
    onError: (code: string, message: string) => void;
    onEnd: () => void;
  }): void {
    const Ctor = this.getConstructor();
    if (!Ctor) {
      opts.onError('STT_UNSUPPORTED', 'Browser SpeechRecognition is unavailable; use text input.');
      opts.onEnd();
      return;
    }

    this.stopListening();
    this.finalized = false;
    const rec = new Ctor();
    rec.lang = opts.language || 'en-IN';
    rec.interimResults = true;
    rec.continuous = false;
    rec.maxAlternatives = 1;

    rec.onresult = (event) => {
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
      const code = ev.error || 'STT_ERROR';
      if (code === 'not-allowed' || code === 'service-not-allowed') {
        opts.onError('MIC_PERMISSION_DENIED', 'Microphone permission was denied. Enable mic access or continue in text mode.');
      } else if (code !== 'aborted') {
        opts.onError(code.toUpperCase(), `Speech recognition issue (${code}).`);
      }
    };

    rec.onend = () => {
      this.recognition = null;
      opts.onEnd();
    };

    this.recognition = rec;
    try {
      rec.start();
    } catch {
      opts.onError('STT_START_FAILED', 'Could not start browser speech capture.');
      opts.onEnd();
    }
  }

  public stopListening(): void {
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

  public isSupported(): boolean {
    return typeof window !== 'undefined' && 'speechSynthesis' in window;
  }

  public speak(text: string, opts: { rate: number; onStart?: () => void; onEnd?: () => void }): void {
    if (!this.isSupported() || !text.trim()) {
      opts.onEnd?.();
      return;
    }
    try {
      window.speechSynthesis.cancel();
      const utt = new SpeechSynthesisUtterance(text);
      utt.rate = Math.min(2.0, Math.max(0.6, opts.rate || 1.05));
      utt.lang = 'en-IN';
      utt.onstart = () => opts.onStart?.();
      utt.onend = () => opts.onEnd?.();
      utt.onerror = () => opts.onEnd?.();
      window.speechSynthesis.speak(utt);
    } catch {
      opts.onEnd?.();
    }
  }

  public stop(): void {
    if (this.isSupported()) {
      try {
        window.speechSynthesis.cancel();
      } catch {}
    }
  }
}

/** Play a brief 480Hz/720Hz acknowledgement chime using Web Audio without mic feedback loops. */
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
    gain.gain.setValueAtTime(0.08, ctx.currentTime);
    gain.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + 0.14);
    osc.connect(gain);
    gain.connect(ctx.destination);
    osc.start();
    osc.stop(ctx.currentTime + 0.15);
    setTimeout(() => {
      ctx.close().catch(() => {});
    }, 250);
  } catch {}
}
