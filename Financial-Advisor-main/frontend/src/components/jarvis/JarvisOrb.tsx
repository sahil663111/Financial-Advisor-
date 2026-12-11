'use client';

import type { JarvisRuntimeState } from '@/lib/jarvis/types';

interface JarvisOrbProps {
  state: JarvisRuntimeState;
  micLevel: number;
  size?: 'sm' | 'lg';
  onClick?: () => void;
}

const STATE_COLORS: Record<JarvisRuntimeState, { ring: string; glow: string; label: string }> = {
  DISABLED:          { ring: '#64748b', glow: 'rgba(100,116,139,0.2)', label: 'Off' },
  STANDBY:           { ring: '#06b6d4', glow: 'rgba(6,182,212,0.3)',   label: 'Standby' },
  ARMING:            { ring: '#0ea5e9', glow: 'rgba(14,165,233,0.4)',  label: 'Arming' },
  ARMED:             { ring: '#14b8a6', glow: 'rgba(20,184,166,0.45)', label: 'Armed' },
  PAUSED:            { ring: '#f59e0b', glow: 'rgba(245,158,11,0.35)', label: 'Paused' },
  FIRST_CLAP:        { ring: '#38bdf8', glow: 'rgba(56,189,248,0.65)', label: 'Clap 1' },
  ACTIVATING:        { ring: '#22d3ee', glow: 'rgba(34,211,238,0.7)',  label: 'Waking' },
  GREETING:          { ring: '#38bdf8', glow: 'rgba(56,189,248,0.7)',  label: 'Greeting' },
  LISTENING:         { ring: '#22d3ee', glow: 'rgba(34,211,238,0.75)', label: 'Listening' },
  TRANSCRIBING:      { ring: '#22d3ee', glow: 'rgba(34,211,238,0.6)',  label: 'Transcribing' },
  THINKING:          { ring: '#6366f1', glow: 'rgba(99,102,241,0.65)', label: 'Thinking' },
  EXECUTING:         { ring: '#10b981', glow: 'rgba(16,185,129,0.65)', label: 'Executing' },
  AWAITING_APPROVAL: { ring: '#f59e0b', glow: 'rgba(245,158,11,0.65)', label: 'Confirm' },
  SPEAKING:          { ring: '#38bdf8', glow: 'rgba(56,189,248,0.65)', label: 'Speaking' },
  ERROR:             { ring: '#f43f5e', glow: 'rgba(244,63,94,0.6)',   label: 'Error' },
  OFFLINE:           { ring: '#64748b', glow: 'rgba(100,116,139,0.2)', label: 'Offline' },
};

export default function JarvisOrb({ state, micLevel, size = 'sm', onClick }: JarvisOrbProps) {
  const palette = STATE_COLORS[state] || STATE_COLORS.STANDBY;
  const px = size === 'lg' ? 88 : 52;
  const pulseScale = 1 + Math.min(0.28, micLevel * 0.45);
  const animated = ['ARMED', 'FIRST_CLAP', 'ACTIVATING', 'GREETING', 'LISTENING', 'THINKING', 'EXECUTING', 'SPEAKING'].includes(state);

  return (
    <button
      type="button"
      onClick={onClick}
      aria-label={`JARVIS Assistant (${palette.label})`}
      className="relative inline-flex items-center justify-center rounded-full focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-400 cursor-pointer select-none"
      style={{
        width: px,
        height: px,
        boxShadow: `0 0 ${size === 'lg' ? 28 : 18}px ${palette.glow}`,
        background: 'radial-gradient(circle at 35% 35%, rgba(15,23,42,0.95), rgba(2,6,23,0.98))',
        border: `1.5px solid ${palette.ring}`,
      }}
    >
      <svg
        viewBox="0 0 100 100"
        className="w-full h-full p-1 motion-reduce:animate-none"
        style={{ transform: `scale(${pulseScale})`, transition: 'transform 90ms ease-out' }}
      >
        <circle
          cx="50"
          cy="50"
          r="42"
          fill="none"
          stroke={palette.ring}
          strokeWidth="1.5"
          strokeDasharray="10 6"
          className={animated ? 'animate-spin' : ''}
          style={{ transformOrigin: '50px 50px', animationDuration: '9s' }}
        />
        <circle
          cx="50"
          cy="50"
          r="31"
          fill="none"
          stroke={palette.ring}
          strokeOpacity="0.6"
          strokeWidth="2"
          strokeDasharray="18 8"
          className={animated ? 'animate-spin' : ''}
          style={{ transformOrigin: '50px 50px', animationDirection: 'reverse', animationDuration: '5s' }}
        />
        <circle cx="50" cy="50" r={12 + micLevel * 8} fill={palette.ring} fillOpacity="0.25" />
        <circle cx="50" cy="50" r="8" fill={palette.ring} />
      </svg>
    </button>
  );
}
