'use client';

import { useState } from 'react';
import { useJarvis } from '@/contexts/JarvisContext';
import { Mic, MicOff, RotateCcw, ShieldAlert, Volume2, VolumeX } from 'lucide-react';

export default function ClapCalibration() {
  const {
    runtimeState,
    micPermission,
    micLevel,
    noiseFloor,
    lastTransients,
    lastPairGapMs,
    calibrationTestOnly,
    setCalibrationTestOnly,
    prefs,
    armAudioStandby,
    disarmAudioStandby,
    updatePrefs,
  } = useJarvis();

  const [consentChecked, setConsentChecked] = useState(prefs.consent_mic_background);
  const [saving, setSaving] = useState(false);
  const isArmed = ['ARMED_IN_BROWSER', 'FIRST_CLAP', 'PAUSED_BY_BROWSER'].includes(runtimeState);

  const handleArm = async () => {
    if (!consentChecked) return;
    setSaving(true);
    try {
      await armAudioStandby(true);
    } finally {
      setSaving(false);
    }
  };

  const handleReset = async () => {
    await updatePrefs({
      sensitivity: 0.65,
      min_clap_interval_ms: 150,
      max_clap_interval_ms: 700,
      cooldown_ms: 2000,
      quiet_mode: false,
    });
  };

  return (
    <div className="space-y-4 text-xs text-slate-200">
      {/* Header / Demo Cue */}
      <div className="p-3 rounded-xl bg-slate-800/70 border border-cyan-500/30 space-y-2">
        <div className="flex items-center justify-between">
          <span className="font-semibold text-cyan-300">Clap Twice to Wake — Local Audio DSP</span>
          <span className="px-2 py-0.5 rounded-full text-[10px] font-mono bg-slate-900 border border-slate-700">
            {runtimeState}
          </span>
        </div>
        <p className="text-[11px] text-slate-400">
          Standby audio is processed locally via Web Audio PCM transient &amp; crest-factor analysis. No raw standby audio is sent to the server or LLM.
        </p>

        {!isArmed ? (
          <div className="space-y-2 pt-1">
            <label className="flex items-start gap-2 cursor-pointer text-[11px] text-slate-300">
              <input
                type="checkbox"
                checked={consentChecked}
                onChange={(e) => setConsentChecked(e.target.checked)}
                className="mt-0.5 accent-cyan-500"
              />
              <span>
                I consent to enabling the browser microphone for local double-clap detection while this tab is open.
              </span>
            </label>
            <button
              type="button"
              disabled={!consentChecked || saving}
              onClick={handleArm}
              className="btn-primary w-full py-2 text-xs disabled:opacity-50"
            >
              <Mic size={14} /> {saving ? 'Requesting Mic...' : 'Enable Microphone & Arm Clap Wake'}
            </button>
          </div>
        ) : (
          <button
            type="button"
            onClick={disarmAudioStandby}
            className="btn-secondary w-full py-2 text-xs text-rose-300 border-rose-500/40"
          >
            <MicOff size={14} /> Disable Microphone &amp; Release Tracks
          </button>
        )}

        <p className="text-[10px] text-slate-400">
          Permission: <strong className="text-white">{micPermission}</strong> · Background tabs pause detection automatically (`PAUSED_BY_BROWSER`).
        </p>
      </div>

      {/* Live Audio Meter & Transient Feedback */}
      <div className="p-3 rounded-xl bg-slate-900/80 border border-slate-800 space-y-2.5">
        <div className="flex items-center justify-between text-[11px]">
          <span className="text-slate-400">Live Input Level</span>
          <span className="font-mono text-cyan-400">Floor {noiseFloor.toFixed(4)}</span>
        </div>
        <div className="h-2.5 w-full rounded-full bg-slate-800 overflow-hidden">
          <div
            className="h-full bg-gradient-to-r from-cyan-500 to-emerald-400 transition-all duration-75"
            style={{ width: `${Math.round(micLevel * 100)}%` }}
          />
        </div>

        <div className="grid grid-cols-2 gap-2 pt-1">
          <div className={`p-2 rounded-lg border text-center ${
            runtimeState === 'FIRST_CLAP' || lastPairGapMs !== null
              ? 'border-cyan-400 bg-cyan-500/15 text-cyan-200'
              : 'border-slate-800 bg-slate-950/60 text-slate-500'
          }`}>
            Clap 1 {runtimeState === 'FIRST_CLAP' ? 'Detected' : 'Standby'}
          </div>
          <div className={`p-2 rounded-lg border text-center ${
            lastPairGapMs !== null
              ? 'border-emerald-400 bg-emerald-500/15 text-emerald-200'
              : 'border-slate-800 bg-slate-950/60 text-slate-500'
          }`}>
            Clap 2 {lastPairGapMs !== null ? `(${lastPairGapMs} ms)` : 'Waiting'}
          </div>
        </div>

        <label className="flex items-center justify-between pt-1 cursor-pointer">
          <span className="text-[11px] text-slate-300">Test-only calibration (detect claps without waking tools)</span>
          <input
            type="checkbox"
            checked={calibrationTestOnly}
            onChange={(e) => setCalibrationTestOnly(e.target.checked)}
            className="accent-cyan-500"
          />
        </label>

        {lastTransients.length > 0 && (
          <div className="space-y-1 max-h-24 overflow-y-auto pt-1 border-t border-slate-800">
            {lastTransients.map((t, idx) => (
              <div key={idx} className="flex justify-between text-[10px] font-mono">
                <span className={t.accepted ? 'text-emerald-400' : 'text-amber-400'}>{t.reason}</span>
                <span className="text-slate-400">SNR {t.snrDb}dB · CF {t.crestFactor}</span>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Tunable Parameters */}
      <div className="p-3 rounded-xl bg-slate-900/80 border border-slate-800 space-y-2.5">
        <div>
          <div className="flex justify-between text-[11px] mb-1">
            <span>Sensitivity</span>
            <span className="font-mono text-cyan-300">{prefs.sensitivity.toFixed(2)}</span>
          </div>
          <input
            type="range"
            min="0.1"
            max="1.0"
            step="0.05"
            value={prefs.sensitivity}
            onChange={(e) => updatePrefs({ sensitivity: Number(e.target.value) })}
            className="w-full accent-cyan-500"
          />
        </div>

        <div className="grid grid-cols-2 gap-3">
          <div>
            <label className="text-[10px] text-slate-400">Min Gap (ms): {prefs.min_clap_interval_ms}</label>
            <input
              type="range"
              min="80"
              max="400"
              step="10"
              value={prefs.min_clap_interval_ms}
              onChange={(e) => updatePrefs({ min_clap_interval_ms: Number(e.target.value) })}
              className="w-full accent-cyan-500"
            />
          </div>
          <div>
            <label className="text-[10px] text-slate-400">Max Gap (ms): {prefs.max_clap_interval_ms}</label>
            <input
              type="range"
              min="350"
              max="1200"
              step="25"
              value={prefs.max_clap_interval_ms}
              onChange={(e) => updatePrefs({ max_clap_interval_ms: Number(e.target.value) })}
              className="w-full accent-cyan-500"
            />
          </div>
        </div>

        <div className="flex flex-wrap gap-2 pt-1">
          <button
            type="button"
            onClick={() => updatePrefs({ tts_enabled: !prefs.tts_enabled })}
            className="btn-secondary py-1 px-2.5 text-[11px]"
          >
            {prefs.tts_enabled ? <Volume2 size={12} /> : <VolumeX size={12} />}
            Voice Output: {prefs.tts_enabled ? 'On' : 'Muted'}
          </button>
          <button
            type="button"
            onClick={() => updatePrefs({ quiet_mode: !prefs.quiet_mode })}
            className="btn-secondary py-1 px-2.5 text-[11px]"
          >
            Quiet Chime: {prefs.quiet_mode ? 'Off' : 'On'}
          </button>
          <button
            type="button"
            onClick={handleReset}
            className="btn-secondary py-1 px-2.5 text-[11px] ml-auto"
          >
            <RotateCcw size={12} /> Reset
          </button>
        </div>
      </div>

      <div className="flex items-start gap-2 p-2.5 rounded-lg bg-slate-900/60 border border-slate-800 text-[10px] text-slate-400">
        <ShieldAlert size={14} className="text-amber-400 shrink-0 mt-0.5" />
        <span>
          Single claps, continuous fan noise, clipping, and speech do not trigger wake events. For always-on tray activation while browsers are closed, install the optional Windows `desktop-agent`.
        </span>
      </div>
    </div>
  );
}
