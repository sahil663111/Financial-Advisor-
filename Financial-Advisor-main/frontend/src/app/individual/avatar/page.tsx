'use client';

import { useCallback, useEffect, useRef, useState } from 'react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import { ai as aiApi } from '@/lib/api';
import { useTheme } from '@/contexts/ThemeContext';
import { formatINR } from '@/lib/utils';
import { AvatarCanvas } from '@/components/AvatarCanvas';
import { AvatarState } from '@/scene/avatar/AdvisorAvatar';
import { AVATAR_MODELS, AvatarModelChoice } from '@/scene/avatar/GlbAdvisorAvatar';
import { getLanguageById, INDIAN_LANGUAGES } from '@/services/avatarLanguages';
import {
  DEFAULT_ELEVENLABS_CONFIG,
  ELEVENLABS_FEMALE_VOICE_ID,
  ELEVENLABS_MALE_VOICE_ID,
  useVoiceConversation,
} from '@/hooks/useVoiceConversation';
import {
  Mic, MicOff, Send, Volume2, VolumeX, Square, PhoneCall,
  Sparkles, RefreshCw, Loader2, ShieldCheck, Wallet, TrendingUp, Compass, KeyRound
} from 'lucide-react';

interface ChatMsg {
  id: string;
  role: 'user' | 'assistant';
  content: string;
}

const QUICK_QUESTIONS = [
  'Audit my monthly spending, budgets, and recurring subscriptions',
  'Is my investment portfolio aligned with my age and risk appetite?',
  'Give me a step-by-step plan to hit my financial goals faster',
  'How is my credit health and total debt situation?',
];

export default function FinancialAvatarPage() {
  const { colorMode } = useTheme();
  const isLight = colorMode === 'light';
  const [contextData, setContextData] = useState<any>(null);
  const [loadingCtx, setLoadingCtx] = useState(true);
  const [messages, setMessages] = useState<ChatMsg[]>([]);
  const [inputText, setInputText] = useState('');
  const [isThinking, setIsThinking] = useState(false);

  const [modelChoice, setModelChoice] = useState<AvatarModelChoice>('male-talking-avatar');
  const [languageId, setLanguageId] = useState('en-IN');
  const [handsFree, setHandsFree] = useState(true);
  const [inVoiceCall, setInVoiceCall] = useState(false);
  const [speechPulseCounter, setSpeechPulseCounter] = useState(0);
  const [elevenKey, setElevenKey] = useState<string>(DEFAULT_ELEVENLABS_CONFIG.apiKey);
  const [showVoiceKey, setShowVoiceKey] = useState(false);

  useEffect(() => {
    try {
      const saved = localStorage.getItem('elevenlabs_api_key_v1');
      if (saved && !DEFAULT_ELEVENLABS_CONFIG.apiKey) {
        setElevenKey(saved);
      }
    } catch {}
  }, []);

  const voiceGender: 'male' | 'female' =
    modelChoice === 'human-talking-avatar' ? 'female' : 'male';

  const elevenLabsConfig = {
    enabled: Boolean(elevenKey.trim()),
    apiKey: elevenKey.trim(),
    voiceId: voiceGender === 'female' ? ELEVENLABS_FEMALE_VOICE_ID : ELEVENLABS_MALE_VOICE_ID,
  };

  const chatEndRef = useRef<HTMLDivElement | null>(null);
  const messagesRef = useRef<ChatMsg[]>(messages);
  messagesRef.current = messages;
  const sendRef = useRef<(txt: string) => void>(() => {});

  const handleWordPulse = useCallback(() => {
    setSpeechPulseCounter((c) => c + 1);
  }, []);

  const voice = useVoiceConversation({
    languageId,
    voiceGender,
    elevenLabsConfig,
    handsFree,
    onFinalTranscript: (transcript) => {
      sendRef.current(transcript);
    },
    onWordPulse: handleWordPulse,
  });

  const loadContext = useCallback(async () => {
    setLoadingCtx(true);
    try {
      const res = await aiApi.avatarContext();
      setContextData(res);
      setMessages((prev) =>
        prev.length > 0
          ? prev
          : [
              {
                id: 'welcome-ctx',
                role: 'assistant',
                content: res.personalized_greeting,
              },
            ]
      );
    } catch {
      setMessages((prev) =>
        prev.length > 0
          ? prev
          : [
              {
                id: 'welcome-fallback',
                role: 'assistant',
                content: 'Namaste! Ask me anything about your personal finances, budgets, or investments.',
              },
            ]
      );
    } finally {
      setLoadingCtx(false);
    }
  }, []);

  useEffect(() => {
    loadContext();
  }, [loadContext]);

  useEffect(() => {
    chatEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages, isThinking]);

  const sendMessage = useCallback(
    async (rawText: string) => {
      const text = rawText.trim();
      if (!text || isThinking) return;

      voice.unlockAudio();
      voice.stopSpeaking();

      const userMsg: ChatMsg = { id: `u-${Date.now()}`, role: 'user', content: text };
      setMessages((prev) => [...prev, userMsg]);
      setInputText('');
      setIsThinking(true);

      try {
        const lang = getLanguageById(languageId);
        const history = messagesRef.current.slice(-10).map((m) => ({
          role: m.role,
          content: m.content,
        }));
        const res = await aiApi.avatarChat({
          message: text,
          history,
          language_id: languageId,
          language_instruction: lang.promptInstruction,
        });

        const botMsg: ChatMsg = {
          id: `a-${Date.now()}`,
          role: 'assistant',
          content: res.reply,
        };
        setMessages((prev) => [...prev, botMsg]);
        if (voice.voiceEnabled) {
          voice.speak(res.reply);
        }
      } catch (err: any) {
        setMessages((prev) => [
          ...prev,
          {
            id: `err-${Date.now()}`,
            role: 'assistant',
            content: `Could not reach the advisor backend: ${err?.message || 'Unknown error'}`,
          },
        ]);
      } finally {
        setIsThinking(false);
      }
    },
    [isThinking, languageId, voice]
  );

  sendRef.current = sendMessage;

  const avatarState: AvatarState = voice.isListening
    ? 'listening'
    : isThinking
    ? 'thinking'
    : voice.isSpeaking
    ? 'speaking'
    : 'idle';

  const snap = contextData?.snapshot;

  return (
    <div className="space-y-5 pb-6">
      {/* Header + Live Individual Context HUD */}
      <div className="flex items-start justify-between flex-wrap gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight flex items-center gap-2">
            <Sparkles size={20} style={{ color: 'rgb(var(--color-primary))' }} />
            3D Financial Advisor Avatar
          </h1>
          <p className="text-xs text-slate-400 mt-0.5">
            Interactive 3D talking advisor hydrated with your live income, expenses, budgets, portfolio, credit &amp; age glide path
          </p>
        </div>

        <button onClick={loadContext} disabled={loadingCtx} className="btn-secondary text-xs py-2 px-3.5">
          <RefreshCw size={13} className={loadingCtx ? 'animate-spin' : ''} /> Refresh My Context
        </button>
      </div>

      {/* Live Financial Context Pills */}
      {snap && (
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
          <div className="card p-3.5 flex items-center gap-3">
            <Wallet size={18} className="text-emerald-500 shrink-0" />
            <div className="min-w-0">
              <p className="text-[11px] text-slate-400">Monthly Savings</p>
              <p className="text-sm font-bold tabular-nums truncate" data-sensitive="true">
                {formatINR(snap.monthly_savings, true)} ({snap.savings_rate_pct}%)
              </p>
            </div>
          </div>
          <div className="card p-3.5 flex items-center gap-3">
            <TrendingUp size={18} style={{ color: 'rgb(var(--color-primary))' }} className="shrink-0" />
            <div className="min-w-0">
              <p className="text-[11px] text-slate-400">Portfolio Value</p>
              <p className="text-sm font-bold tabular-nums truncate" data-sensitive="true">
                {formatINR(snap.portfolio_value, true)}
              </p>
            </div>
          </div>
          <div className="card p-3.5 flex items-center gap-3">
            <Compass size={18} className="text-amber-500 shrink-0" />
            <div className="min-w-0">
              <p className="text-[11px] text-slate-400">Age Risk Glide</p>
              <p className="text-sm font-bold truncate">
                Age {snap.age || 32} · {snap.target_allocation?.equity_pct ?? 65}% Eq
              </p>
            </div>
          </div>
          <div className="card p-3.5 flex items-center gap-3">
            <ShieldCheck size={18} className="text-cyan-500 shrink-0" />
            <div className="min-w-0">
              <p className="text-[11px] text-slate-400">Health &amp; Credit</p>
              <p className="text-sm font-bold truncate">
                {snap.health_score ?? '—'}/100 · {snap.credit_score ?? '—'}
              </p>
            </div>
          </div>
        </div>
      )}

      {/* Main Vertical Stack: 3D Avatar on Top + Personalized Solutions Chat Below */}
      <div className="flex flex-col gap-5 w-full">
        {/* TOP: 3D Avatar Viewport + Voice Controls */}
        <div className="card p-5 flex flex-col gap-3.5 min-w-0 w-full">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
            <select
              value={modelChoice}
              onChange={(e) => setModelChoice(e.target.value as AvatarModelChoice)}
              className="select py-2 px-3 text-xs w-full"
            >
              {(Object.keys(AVATAR_MODELS) as AvatarModelChoice[]).map((key) => (
                <option key={key} value={key}>
                  {AVATAR_MODELS[key].label}
                </option>
              ))}
            </select>

            <select
              value={languageId}
              onChange={(e) => setLanguageId(e.target.value)}
              className="select py-2 px-3 text-xs w-full"
            >
              {INDIAN_LANGUAGES.map((lang) => (
                <option key={lang.id} value={lang.id}>
                  {lang.label} ({lang.nativeLabel})
                </option>
              ))}
            </select>
          </div>

          {/* 3D Canvas Container */}
          <div className="relative h-[380px] sm:h-[420px] w-full rounded-2xl overflow-hidden bg-[#0b1220] border border-slate-800">
            <AvatarCanvas
              avatarState={avatarState}
              speechPulseCounter={speechPulseCounter}
              modelChoice={modelChoice}
            />
            <div className="absolute top-3 left-3 px-2.5 py-1 rounded-full bg-black/55 backdrop-blur text-[11px] text-white keep-white flex items-center gap-1.5">
              <span
                className={`w-2 h-2 rounded-full ${
                  avatarState === 'speaking'
                    ? 'bg-emerald-400 animate-pulse'
                    : avatarState === 'listening'
                    ? 'bg-rose-400 animate-pulse'
                    : avatarState === 'thinking'
                    ? 'bg-amber-400 animate-pulse'
                    : 'bg-slate-400'
                }`}
              />
              {avatarState === 'speaking'
                ? 'Speaking...'
                : avatarState === 'listening'
                ? 'Listening...'
                : avatarState === 'thinking'
                ? 'Analyzing your data...'
                : 'Ready (Drag to orbit)'}
            </div>
          </div>

          {/* Voice Action Bar — 1-on-1 Voice-to-Voice Call Primary */}
          <div className="flex items-center justify-between flex-wrap gap-2">
            <div className="flex items-center gap-2 flex-wrap">
              <button
                onClick={() => {
                  voice.unlockAudio();
                  if (inVoiceCall || voice.isListening) {
                    setInVoiceCall(false);
                    setHandsFree(false);
                    voice.stopListening();
                    voice.stopSpeaking();
                  } else {
                    setInVoiceCall(true);
                    setHandsFree(true);
                    voice.setVoiceEnabled(true);
                    voice.startListening();
                  }
                }}
                disabled={!voice.sttSupported}
                className={inVoiceCall || voice.isListening ? 'btn-danger py-2.5 px-5 text-xs font-semibold' : 'btn-primary py-2.5 px-5 text-xs font-semibold'}
              >
                {inVoiceCall || voice.isListening ? <MicOff size={14} /> : <PhoneCall size={14} />}
                {inVoiceCall || voice.isListening ? 'End 1-on-1 Voice Call' : 'Start 1-on-1 Voice Call'}
              </button>

              <button
                onClick={() => setHandsFree((h) => !h)}
                className={handsFree ? 'btn-secondary py-2 px-3 text-xs border-emerald-500/40 text-emerald-500' : 'btn-secondary py-2 px-3 text-xs'}
                title="Automatically listen again after the avatar finishes speaking"
              >
                <Mic size={13} /> {handsFree ? 'Auto-Listen ON' : 'Push-to-Talk'}
              </button>
            </div>

            <div className="flex items-center gap-2">
              {voice.isSpeaking && (
                <button onClick={voice.stopSpeaking} className="btn-secondary py-2 px-3 text-xs">
                  <Square size={12} /> Stop Voice
                </button>
              )}
              <button
                onClick={() => setShowVoiceKey((v) => !v)}
                className={elevenLabsConfig.enabled ? 'btn-primary py-2 px-3 text-xs' : 'btn-secondary py-2 px-3 text-xs'}
                title="Configure ElevenLabs API Key"
              >
                <KeyRound size={13} /> {elevenLabsConfig.enabled ? `11Labs (${voiceGender})` : '11Labs Key'}
              </button>
              <button
                onClick={() => voice.setVoiceEnabled(!voice.voiceEnabled)}
                className="btn-secondary py-2 px-3 text-xs"
                title={voice.voiceEnabled ? 'Mute voice output' : 'Enable voice output'}
              >
                {voice.voiceEnabled ? <Volume2 size={14} /> : <VolumeX size={14} />}
              </button>
            </div>
          </div>

          {showVoiceKey && (
            <div className="flex items-center gap-2 pt-1">
              <input
                type="password"
                className="input py-1.5 px-3 text-xs flex-1"
                placeholder="Paste ElevenLabs API Key (sk_...)"
                value={elevenKey}
                onChange={(e) => {
                  const val = e.target.value;
                  setElevenKey(val);
                  try {
                    localStorage.setItem('elevenlabs_api_key_v1', val);
                  } catch {}
                }}
              />
              <button onClick={() => setShowVoiceKey(false)} className="btn-secondary py-1.5 px-3 text-xs">
                Save
              </button>
            </div>
          )}

          {voice.interimTranscript && (
            <p className="text-xs text-indigo-400 italic px-1">Hearing: &ldquo;{voice.interimTranscript}&rdquo;</p>
          )}
          {voice.micError && <p className="text-xs text-rose-400 px-1">{voice.micError}</p>}
        </div>

        {/* BOTTOM: Personalized Advisor Conversation */}
        <div className="card p-5 flex flex-col h-[460px] min-w-0 w-full">
          <div className="flex items-center justify-between pb-3 border-b border-slate-800/20">
            <div>
              <h2 className="text-sm font-semibold">Personalized Solutions Chat</h2>
              <p className="text-[11px] text-slate-400">
                Context loaded: {snap ? `${snap.budgets_count} budgets · ${snap.goals_count} goals · ₹${Math.round(snap.subscriptions_burn)}/mo subs` : 'Syncing...'}
              </p>
            </div>
            {snap && (
              <button
                onClick={() => {
                  voice.unlockAudio();
                  voice.speak(contextData.personalized_greeting);
                }}
                className="btn-secondary py-1.5 px-3 text-xs"
              >
                <Volume2 size={13} /> Speak Summary
              </button>
            )}
          </div>

          {/* Quick Personalized Prompts */}
          <div className="flex flex-wrap gap-1.5 py-2.5 border-b border-slate-800/15">
            {QUICK_QUESTIONS.map((q) => (
              <button
                key={q}
                onClick={() => sendMessage(q)}
                disabled={isThinking}
                className="text-[11px] px-2.5 py-1 rounded-full border border-slate-700/30 hover:border-current transition-colors cursor-pointer"
              >
                {q}
              </button>
            ))}
          </div>

          {/* Messages */}
          <div className="flex-1 overflow-y-auto py-3 space-y-3 pr-1">
            {messages.map((m) => (
              <div
                key={m.id}
                className={`flex ${m.role === 'user' ? 'justify-end' : 'justify-start'}`}
              >
                <div
                  className={`max-w-[85%] rounded-2xl px-4 py-2.5 text-sm leading-relaxed ${
                    m.role === 'user'
                      ? 'btn-primary rounded-br-sm text-left'
                      : isLight
                      ? 'bg-[#F4F5F7] text-slate-900 border border-gray-200/80'
                      : 'bg-slate-800/40 text-slate-100 border border-slate-700/40'
                  }`}
                >
                  <div className={`prose prose-sm max-w-none ${m.role === 'user' || !isLight ? 'prose-invert' : 'prose-slate'}`}>
                    <ReactMarkdown remarkPlugins={[remarkGfm]}>{m.content}</ReactMarkdown>
                  </div>
                </div>
              </div>
            ))}
            {isThinking && (
              <div className="flex items-center gap-2 text-xs text-slate-400 px-2">
                <Loader2 size={14} className="animate-spin" /> Analyzing your financial profile...
              </div>
            )}
            <div ref={chatEndRef} />
          </div>

          {/* Input Bar */}
          <form
            onSubmit={(e) => {
              e.preventDefault();
              sendMessage(inputText);
            }}
            className="flex gap-2 pt-2 border-t border-slate-800/20"
          >
            <input
              type="text"
              className="input py-2.5 text-sm flex-1"
              placeholder="Ask your 3D advisor for a personalized plan..."
              value={inputText}
              onChange={(e) => setInputText(e.target.value)}
            />
            <button type="submit" disabled={isThinking || !inputText.trim()} className="btn-primary px-4">
              <Send size={15} />
            </button>
          </form>
        </div>
      </div>
    </div>
  );
}
