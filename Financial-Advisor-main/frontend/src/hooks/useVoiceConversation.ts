'use client';
import { useCallback, useEffect, useRef, useState } from 'react';
import { getLanguageById } from '@/services/avatarLanguages';

interface SpeechRecognitionAlternativeLike {
  transcript: string;
}

interface SpeechRecognitionResultLike {
  isFinal: boolean;
  length: number;
  [index: number]: SpeechRecognitionAlternativeLike;
}

interface SpeechRecognitionEventLike {
  resultIndex: number;
  results: {
    length: number;
    [index: number]: SpeechRecognitionResultLike;
  };
}

interface SpeechRecognitionErrorEventLike {
  error: string;
}

interface SpeechRecognitionInstance {
  continuous: boolean;
  interimResults: boolean;
  lang: string;
  onresult: ((event: SpeechRecognitionEventLike) => void) | null;
  onerror: ((event: SpeechRecognitionErrorEventLike) => void) | null;
  onend: (() => void) | null;
  start: () => void;
  stop: () => void;
  abort: () => void;
}

type SpeechRecognitionConstructor = new () => SpeechRecognitionInstance;

// Tiny 0.05s silent WAV data URI used to unlock a persistent HTMLAudioElement on user gesture
const SILENT_WAV_DATA_URI =
  'data:audio/wav;base64,UklGRigAAABXQVZFZm10IBIAAAABAAEARKwAAIhYAQACABAAAABkYXRhAgAAAAEA';

function getSpeechRecognitionCtor(): SpeechRecognitionConstructor | null {
  const w = window as unknown as {
    SpeechRecognition?: SpeechRecognitionConstructor;
    webkitSpeechRecognition?: SpeechRecognitionConstructor;
  };
  return w.SpeechRecognition ?? w.webkitSpeechRecognition ?? null;
}

function cleanForSpeech(text: string): string {
  return text
    .replace(/```[\s\S]*?```/g, ' ')
    .replace(/[*_`#>]/g, '')
    .replace(/\n{2,}/g, '. ')
    .replace(/\n/g, ' ')
    .replace(/\s+/g, ' ')
    .trim();
}

function splitIntoTtsChunks(text: string, maxLen = 175): string[] {
  const sentences = text.split(/(?<=[.?!à¥¤,])\s+/);
  const chunks: string[] = [];
  let current = '';

  for (const s of sentences) {
    if (!s) continue;
    if ((current + ' ' + s).trim().length <= maxLen) {
      current = (current + ' ' + s).trim();
    } else {
      if (current) chunks.push(current);
      if (s.length <= maxLen) {
        current = s;
      } else {
        const words = s.split(' ');
        let part = '';
        for (const w of words) {
          if ((part + ' ' + w).trim().length <= maxLen) {
            part = (part + ' ' + w).trim();
          } else {
            if (part) chunks.push(part);
            part = w;
          }
        }
        current = part;
      }
    }
  }
  if (current) chunks.push(current);
  return chunks;
}

export interface ElevenLabsConfig {
  enabled: boolean;
  apiKey: string;
  voiceId: string;
}

export const ELEVENLABS_MALE_VOICE_ID = 'pNInz6obpgDQGcFmaJgB';
export const ELEVENLABS_FEMALE_VOICE_ID = '21m00Tcm4TlvDq8ikWAM';

export const DEFAULT_ELEVENLABS_CONFIG: ElevenLabsConfig = {
  enabled: Boolean(process.env.NEXT_PUBLIC_ELEVENLABS_API_KEY),
  apiKey: process.env.NEXT_PUBLIC_ELEVENLABS_API_KEY ?? '',
  voiceId: ELEVENLABS_MALE_VOICE_ID,
};

export interface UseVoiceOptions {
  languageId: string;
  voiceGender: 'male' | 'female';
  elevenLabsConfig: ElevenLabsConfig;
  handsFree: boolean;
  onFinalTranscript: (transcript: string) => void;
  onWordPulse: (intensity?: number) => void;
}

export function useVoiceConversation({
  languageId,
  voiceGender,
  elevenLabsConfig,
  handsFree,
  onFinalTranscript,
  onWordPulse,
}: UseVoiceOptions) {
  const [isListening, setIsListening] = useState(false);
  const [interimTranscript, setInterimTranscript] = useState('');
  const [isSpeaking, setIsSpeaking] = useState(false);
  const [voiceEnabled, setVoiceEnabled] = useState(true);
  const [voices, setVoices] = useState<SpeechSynthesisVoice[]>([]);
  const [selectedVoiceURI, setSelectedVoiceURI] = useState<string>('');
  const [speechRate, setSpeechRate] = useState(1.0);
  const [speechPitch, setSpeechPitch] = useState(0.96);
  const [micError, setMicError] = useState<string | null>(null);
  const [ttsStatus, setTtsStatus] = useState<string | null>(null);

  const recognitionRef = useRef<SpeechRecognitionInstance | null>(null);
  const silenceTimerRef = useRef<number | null>(null);
  const persistentAudioRef = useRef<HTMLAudioElement | null>(null);
  const audioUnlockedRef = useRef(false);
  const activeObjectUrlRef = useRef<string | null>(null);
  const pulseTimerRef = useRef<number | null>(null);
  const fallbackTimerRef = useRef<number | null>(null);
  const handsFreeTimerRef = useRef<number | null>(null);
  const speechSessionRef = useRef(0);

  const onFinalRef = useRef(onFinalTranscript);
  const onPulseRef = useRef(onWordPulse);
  const handsFreeRef = useRef(handsFree);
  const langRef = useRef(languageId);
  const genderRef = useRef(voiceGender);

  onFinalRef.current = onFinalTranscript;
  onPulseRef.current = onWordPulse;
  handsFreeRef.current = handsFree;
  langRef.current = languageId;
  genderRef.current = voiceGender;

  const sttSupported =
    typeof window !== 'undefined' && getSpeechRecognitionCtor() !== null;
  const ttsSupported =
    typeof window !== 'undefined' && 'speechSynthesis' in window;

  useEffect(() => {
    if (!ttsSupported) return;

    const loadVoices = () => {
      const available = window.speechSynthesis.getVoices();
      if (available.length === 0) return;
      setVoices(available);

      const targetBcp = getLanguageById(langRef.current).bcp47.toLowerCase();
      const targetLangPrefix = targetBcp.split('-')[0];

      setSelectedVoiceURI((prev) => {
        const current = available.find((v) => v.voiceURI === prev);
        if (current && current.lang.toLowerCase().startsWith(targetLangPrefix)) {
          return prev;
        }
        const exact = available.filter(
          (v) => v.lang.toLowerCase() === targetBcp
        );
        const preferredMale = exact.find((v) =>
          /prabhat|madhur|ravi|hemant|male|andrew|guy/i.test(v.name)
        );
        if (preferredMale) return preferredMale.voiceURI;
        if (exact[0]) return exact[0].voiceURI;

        const prefixMatch = available.find((v) =>
          v.lang.toLowerCase().startsWith(targetLangPrefix)
        );
        if (prefixMatch) return prefixMatch.voiceURI;

        const enMale = available.find(
          (v) =>
            v.lang.startsWith('en') &&
            /prabhat|ravi|andrew|guy|daniel|david|mark/i.test(v.name)
        );
        return (
          enMale?.voiceURI ??
          available.find((v) => v.lang.startsWith('en'))?.voiceURI ??
          available[0].voiceURI
        );
      });
    };

    loadVoices();
    window.speechSynthesis.onvoiceschanged = loadVoices;

    return () => {
      window.speechSynthesis.onvoiceschanged = null;
    };
  }, [ttsSupported, languageId]);

  const getAudioElement = useCallback((): HTMLAudioElement => {
    if (!persistentAudioRef.current) {
      persistentAudioRef.current = new Audio();
    }
    return persistentAudioRef.current;
  }, []);

  /**
   * Unlocks the persistent HTMLAudioElement & SpeechSynthesis during a direct user click/tap
   * so async audio playback after LLM responses is never blocked by Chrome autoplay policies.
   */
  const unlockAudio = useCallback(() => {
    if (!audioUnlockedRef.current) {
      try {
        const audio = getAudioElement();
        audio.src = SILENT_WAV_DATA_URI;
        audio.volume = 0.01;
        const p = audio.play();
        if (p) {
          p.then(() => {
            audioUnlockedRef.current = true;
            audio.pause();
            audio.volume = 1;
          }).catch(() => {});
        }
      } catch {
        // Ignore unlock errors
      }
    }
    try {
      window.speechSynthesis?.resume();
    } catch {
      // Ignore
    }
  }, [getAudioElement]);

  const stopSpeaking = useCallback(() => {
    speechSessionRef.current += 1;
    if (handsFreeTimerRef.current !== null) {
      window.clearTimeout(handsFreeTimerRef.current);
      handsFreeTimerRef.current = null;
    }
    if (pulseTimerRef.current !== null) {
      window.clearInterval(pulseTimerRef.current);
      pulseTimerRef.current = null;
    }
    if (fallbackTimerRef.current !== null) {
      window.clearInterval(fallbackTimerRef.current);
      fallbackTimerRef.current = null;
    }
    if (persistentAudioRef.current) {
      persistentAudioRef.current.onplay = null;
      persistentAudioRef.current.onended = null;
      persistentAudioRef.current.onerror = null;
      persistentAudioRef.current.pause();
      persistentAudioRef.current.removeAttribute('src');
    }
    if (activeObjectUrlRef.current) {
      URL.revokeObjectURL(activeObjectUrlRef.current);
      activeObjectUrlRef.current = null;
    }
    if (
      ttsSupported &&
      (window.speechSynthesis.speaking || window.speechSynthesis.pending)
    ) {
      window.speechSynthesis.cancel();
    }
    setIsSpeaking(false);
  }, [ttsSupported]);

  const stopListening = useCallback(() => {
    if (silenceTimerRef.current !== null) {
      window.clearTimeout(silenceTimerRef.current);
      silenceTimerRef.current = null;
    }
    if (handsFreeTimerRef.current !== null) {
      window.clearTimeout(handsFreeTimerRef.current);
      handsFreeTimerRef.current = null;
    }
    recognitionRef.current?.stop();
    setIsListening(false);
  }, []);

  const startListening = useCallback(() => {
    setMicError(null);
    unlockAudio();
    const Ctor = getSpeechRecognitionCtor();
    if (!Ctor) {
      setMicError(
        'Voice input requires Chrome, Edge, or Safari. Use the backup text bar below.'
      );
      return;
    }

    stopSpeaking();
    if (silenceTimerRef.current !== null) {
      window.clearTimeout(silenceTimerRef.current);
      silenceTimerRef.current = null;
    }

    const recognition = new Ctor();
    // continuous=true prevents Chrome from cutting off mid-sentence on brief pauses
    recognition.continuous = true;
    recognition.interimResults = true;
    recognition.lang = getLanguageById(langRef.current).bcp47;

    let finalBuffer = '';
    let latestInterim = '';
    let submitted = false;

    const resetSilenceTimer = () => {
      if (silenceTimerRef.current !== null) {
        window.clearTimeout(silenceTimerRef.current);
      }
      silenceTimerRef.current = window.setTimeout(() => {
        recognition.stop();
      }, 1700);
    };

    recognition.onresult = (event) => {
      let interim = '';
      for (let i = event.resultIndex; i < event.results.length; i++) {
        const result = event.results[i];
        const text = result[0]?.transcript ?? '';
        if (result.isFinal) {
          finalBuffer += text + ' ';
        } else {
          interim += text;
        }
      }
      latestInterim = interim.trim();
      const combinedPreview = [finalBuffer.trim(), latestInterim]
        .filter(Boolean)
        .join(' ');
      setInterimTranscript(combinedPreview);
      if (combinedPreview) {
        resetSilenceTimer();
      }
    };

    recognition.onerror = (event) => {
      if (silenceTimerRef.current !== null) {
        window.clearTimeout(silenceTimerRef.current);
        silenceTimerRef.current = null;
      }
      if (event.error !== 'no-speech' && event.error !== 'aborted') {
        setMicError(`Mic error: ${event.error}`);
      }
      setIsListening(false);
      setInterimTranscript('');
    };

    recognition.onend = () => {
      if (silenceTimerRef.current !== null) {
        window.clearTimeout(silenceTimerRef.current);
        silenceTimerRef.current = null;
      }
      setIsListening(false);
      setInterimTranscript('');
      if (submitted) return;
      submitted = true;
      const fullTranscript = [finalBuffer.trim(), latestInterim.trim()]
        .filter(Boolean)
        .join(' ')
        .trim();
      if (fullTranscript) {
        onFinalRef.current(fullTranscript);
      }
    };

    recognitionRef.current = recognition;
    setIsListening(true);
    recognition.start();
  }, [stopSpeaking, unlockAudio]);

  const startListeningRef = useRef(startListening);
  startListeningRef.current = startListening;

  const scheduleHandsFreeListen = useCallback(() => {
    if (!handsFreeRef.current) return;
    handsFreeTimerRef.current = window.setTimeout(() => {
      startListeningRef.current();
    }, 450);
  }, []);

  const playAudioBlob = useCallback(
    (blob: Blob, sessionId: number): Promise<void> => {
      return new Promise((resolve, reject) => {
        if (speechSessionRef.current !== sessionId) {
          resolve();
          return;
        }
        if (activeObjectUrlRef.current) {
          URL.revokeObjectURL(activeObjectUrlRef.current);
        }
        const objectUrl = URL.createObjectURL(blob);
        activeObjectUrlRef.current = objectUrl;

        const audio = getAudioElement();
        audio.src = objectUrl;
        audio.playbackRate = speechRate;
        audio.volume = 1;

        const cleanup = () => {
          if (pulseTimerRef.current !== null) {
            window.clearInterval(pulseTimerRef.current);
            pulseTimerRef.current = null;
          }
          audio.onplay = null;
          audio.onended = null;
          audio.onerror = null;
          if (activeObjectUrlRef.current === objectUrl) {
            URL.revokeObjectURL(objectUrl);
            activeObjectUrlRef.current = null;
          }
        };

        audio.onplay = () => {
          setIsSpeaking(true);
          onPulseRef.current(0.95);
          if (pulseTimerRef.current !== null) {
            window.clearInterval(pulseTimerRef.current);
          }
          pulseTimerRef.current = window.setInterval(() => {
            if (speechSessionRef.current !== sessionId) return;
            onPulseRef.current(0.7 + Math.random() * 0.3);
          }, 110);
        };

        audio.onended = () => {
          cleanup();
          resolve();
        };

        audio.onerror = () => {
          cleanup();
          reject(new Error('Audio element playback failed'));
        };

        audio.play().catch((err) => {
          cleanup();
          reject(err);
        });
      });
    },
    [getAudioElement, speechRate]
  );

  const speakWithBrowser = useCallback(
    (clean: string) => {
      if (!ttsSupported) return;

      const startUtterance = (useSelectedVoice: boolean) => {
        const utterance = new SpeechSynthesisUtterance(clean);
        if (useSelectedVoice) {
          const chosen = voices.find((v) => v.voiceURI === selectedVoiceURI);
          if (chosen) {
            utterance.voice = chosen;
            utterance.lang = chosen.lang;
          } else {
            utterance.lang = getLanguageById(langRef.current).bcp47;
          }
        } else {
          utterance.lang = 'en-US';
        }
        utterance.rate = speechRate;
        utterance.pitch = speechPitch;
        utterance.volume = 1;

        let sawBoundary = false;
        let started = false;

        utterance.onstart = () => {
          started = true;
          setIsSpeaking(true);
          onPulseRef.current(0.95);
          if (fallbackTimerRef.current !== null) {
            window.clearInterval(fallbackTimerRef.current);
          }
          fallbackTimerRef.current = window.setInterval(() => {
            if (!sawBoundary) {
              onPulseRef.current(0.85);
            }
          }, 140);
        };

        utterance.onboundary = () => {
          sawBoundary = true;
          onPulseRef.current(1.0);
        };

        const finish = () => {
          if (fallbackTimerRef.current !== null) {
            window.clearInterval(fallbackTimerRef.current);
            fallbackTimerRef.current = null;
          }
          setIsSpeaking(false);
          scheduleHandsFreeListen();
        };

        utterance.onend = finish;
        utterance.onerror = () => {
          if (!started && useSelectedVoice) {
            startUtterance(false);
            return;
          }
          finish();
        };

        try {
          window.speechSynthesis.resume();
        } catch {
          // Ignore
        }
        window.speechSynthesis.speak(utterance);
      };

      window.setTimeout(() => {
        startUtterance(true);
      }, 60);
    },
    [
      ttsSupported,
      voices,
      selectedVoiceURI,
      speechRate,
      speechPitch,
      scheduleHandsFreeListen,
    ]
  );

  const speak = useCallback(
    async (rawText: string) => {
      if (!voiceEnabled) return;
      const clean = cleanForSpeech(rawText);
      if (!clean) return;

      stopSpeaking();
      const sessionId = speechSessionRef.current;
      setTtsStatus(null);

      // 1. Try ElevenLabs if configured
      if (
        elevenLabsConfig.enabled &&
        elevenLabsConfig.apiKey.trim() &&
        elevenLabsConfig.voiceId.trim()
      ) {
        try {
          const url = `https://api.elevenlabs.io/v1/text-to-speech/${encodeURIComponent(
            elevenLabsConfig.voiceId.trim()
          )}`;
          const res = await fetch(url, {
            method: 'POST',
            headers: {
              'Content-Type': 'application/json',
              'xi-api-key': elevenLabsConfig.apiKey.trim(),
            },
            body: JSON.stringify({
              text: clean,
              model_id: 'eleven_multilingual_v2',
              voice_settings: { stability: 0.45, similarity_boost: 0.78 },
            }),
          });
          if (!res.ok) throw new Error(`ElevenLabs ${res.status}`);
          const blob = await res.blob();
          await playAudioBlob(blob, sessionId);
          if (speechSessionRef.current === sessionId) {
            setIsSpeaking(false);
            scheduleHandsFreeListen();
          }
          return;
        } catch (err) {
          setTtsStatus(
            `ElevenLabs unavailable (${
              err instanceof Error ? err.message : 'error'
            }) â€” using free multilingual voice.`
          );
        }
      }

      // 2. Free Multilingual Neural TTS (/api/tts -> Male/Female Indian voices)
      try {
        const langOpt = getLanguageById(langRef.current);
        const tl = langOpt.bcp47.split('-')[0] || 'en';
        const edgeVoice =
          genderRef.current === 'female'
            ? langOpt.femaleEdgeVoice
            : langOpt.maleEdgeVoice;
        const chunks = splitIntoTtsChunks(clean, 450);

        for (const chunk of chunks) {
          if (speechSessionRef.current !== sessionId) return;
          const url = `/api/tts?tl=${encodeURIComponent(
            tl
          )}&voice=${encodeURIComponent(edgeVoice)}&q=${encodeURIComponent(chunk)}`;
          const res = await fetch(url);
          const contentType = res.headers.get('content-type') || '';
          if (!res.ok || !contentType.includes('audio')) {
            throw new Error(`TTS HTTP ${res.status} (${contentType || 'no audio'})`);
          }
          const blob = await res.blob();
          await playAudioBlob(blob, sessionId);
        }

        if (speechSessionRef.current === sessionId) {
          setIsSpeaking(false);
          scheduleHandsFreeListen();
        }
        return;
      } catch (err) {
        const reason = err instanceof Error ? err.message : 'TTS failed';
        setTtsStatus(`Multilingual audio fallback (${reason})`);
        if (speechSessionRef.current === sessionId) {
          speakWithBrowser(clean);
        }
      }
    },
    [
      voiceEnabled,
      elevenLabsConfig,
      stopSpeaking,
      playAudioBlob,
      speakWithBrowser,
      scheduleHandsFreeListen,
    ]
  );

  const toggleListening = useCallback(() => {
    if (isListening) {
      stopListening();
    } else {
      startListening();
    }
  }, [isListening, startListening, stopListening]);

  useEffect(() => {
    return () => {
      if (silenceTimerRef.current !== null) {
        window.clearTimeout(silenceTimerRef.current);
      }
      recognitionRef.current?.abort();
      stopSpeaking();
    };
  }, [stopSpeaking]);

  return {
    sttSupported,
    ttsSupported,
    isListening,
    interimTranscript,
    isSpeaking,
    voiceEnabled,
    setVoiceEnabled,
    voices,
    selectedVoiceURI,
    setSelectedVoiceURI,
    speechRate,
    setSpeechRate,
    speechPitch,
    setSpeechPitch,
    micError,
    ttsStatus,
    unlockAudio,
    startListening,
    stopListening,
    toggleListening,
    speak,
    stopSpeaking,
  };
}

