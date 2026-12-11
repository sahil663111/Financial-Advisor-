'use client';

import { useState } from 'react';
import { useJarvis } from '@/contexts/JarvisContext';
import {
  Activity,
  CheckCircle2,
  Download,
  Mic,
  MicOff,
  RefreshCw,
  RotateCcw,
  ShieldAlert,
  Sparkles,
  Volume2,
  VolumeX,
} from 'lucide-react';

export default function ClapCalibration() {
  const {
    runtimeState,
    micPermission,
    micLevel,
    noiseFloor,
    lastTransients,
    lastPairGapMs,
    testWakeCount,
    calibrationTestOnly,
    setCalibrationTestOnly,
    prefs,
    audioDiagnostics,
    audioInputDevices,
    calibrationWizard,
    armAudioStandby,
    reconnectMicrophone,
    refreshAudioDevices,
    disarmAudioStandby,
    startCalibrationWizard,
    cancelCalibrationWizard,
    applyCalibrationRecommendation,
    exportAudioDiagnosticsJson,
    updatePrefs,
  } = useJarvis();

  const [consentChecked, setConsentChecked] = useState(prefs.consent_mic_background);
  const [saving, setSaving] = useState(false);
  const [showDiagnostics, setShowDiagnostics] = useState(true);
  const [exportNotice, setExportNotice] = useState<string | null>(null);
  const isArmed =
    ['ARMING', 'ARMED', 'FIRST_CLAP', 'PAUSED', 'ACTIVATING', 'GREETING', 'LISTENING', 'SPEAKING'].includes(runtimeState) ||
    (audioDiagnostics.trackState === 'live' && audioDiagnostics.contextState === 'running');

  const handleArm = async () => {
    if (!consentChecked) return;
    setSaving(true);
    try {
      await armAudioStandby(true);
    } finally {
      setSaving(false);
    }
  };

  const handleDeviceChange = async (deviceId: string) => {
    const val = deviceId || null;
    await updatePrefs({ preferred_mic_device_id: val });
    if (isArmed) {
      await armAudioStandby(false, val);
    }
  };

  const handleReset = async () => {
    await updatePrefs({
      sensitivity: 0.65,
      min_clap_interval_ms: 140,
      max_clap_interval_ms: 750,
      cooldown_ms: 2000,
      quiet_mode: false,
      clap_echo_cancellation: false,
      clap_auto_gain: false,
      clap_noise_suppression: false,
    });
  };

  const handleExportDiagnostics = () => {
    const json = exportAudioDiagnosticsJson();
    const blob = new Blob([json], { type: 'application/json' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `jarvis-audio-diagnostics-${Date.now()}.json`;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
    setExportNotice('Exported diagnostics (no PCM audio included).');
    setTimeout(() => setExportNotice(null), 3500);
  };

  return (
    <div className="space-y-3 text-xs text-slate-200">
      {/* Header & Consent Control */}
      <div className="p-3 rounded-xl bg-slate-800/70 border border-cyan-500/30 space-y-2">
        <div className="flex items-center justify-between">
          <span className="font-semibold text-cyan-300">Clap &amp; Wake Standby Controls</span>
          <span className="px-2 py-0.5 rounded-full text-[10px] font-mono bg-slate-900 border border-slate-700">
            {runtimeState}
          </span>
        </div>
        <p className="text-[11px] text-slate-400">
          Standby clap detection runs locally via Web Audio PCM analysis (AudioWorklet with pulled zero-gain sink + AnalyserNode fallback). No raw standby audio leaves your device.
        </p>

        {/* Device selector */}
        <div className="flex items-center gap-1.5">
          <select
            aria-label="Select input microphone"
            className="select text-[11px] py-1 flex-1 bg-slate-900 border-slate-700"
            value={prefs.preferred_mic_device_id || ''}
            onChange={(e) => handleDeviceChange(e.target.value)}
          >
            <option value="">System Default Microphone</option>
            {audioInputDevices.map((d) => (
              <option key={d.deviceId} value={d.deviceId}>
                {d.label}
              </option>
            ))}
          </select>
          <button
            type="button"
            title="Refresh audio devices"
            onClick={() => refreshAudioDevices()}
            className="btn-secondary p-1.5"
          >
            <RefreshCw size={12} />
          </button>
        </div>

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
                I consent to enabling my microphone for local double-clap detection (and optional browser speech wake word) while this tab is open.
              </span>
            </label>
            <button
              type="button"
              disabled={!consentChecked || saving}
              onClick={handleArm}
              className="btn-primary w-full py-2 text-xs disabled:opacity-50"
            >
              <Mic size={14} /> {saving ? 'Verifying Audio Stream...' : 'Enable Microphone & Arm Standby'}
            </button>
          </div>
        ) : (
          <div className="grid grid-cols-2 gap-2">
            <button
              type="button"
              onClick={() => reconnectMicrophone()}
              className="btn-secondary py-1.5 text-xs"
            >
              <RefreshCw size={13} /> Reconnect Mic
            </button>
            <button
              type="button"
              onClick={disarmAudioStandby}
              className="btn-secondary py-1.5 text-xs text-rose-300 border-rose-500/40"
            >
              <MicOff size={13} /> Turn Off Mic
            </button>
          </div>
        )}

        <p className="text-[10px] text-slate-400">
          Permission: <strong className="text-white">{micPermission}</strong> · Context:{' '}
          <strong className="text-white">{audioDiagnostics.contextState}</strong> · Mode:{' '}
          <strong className="text-cyan-300">{audioDiagnostics.captureMode}</strong>
        </p>
      </div>

      {/* Live Audio Meter, Test-Only Indicator & Guided 5-Pair Wizard */}
      <div className="p-3 rounded-xl bg-slate-900/80 border border-slate-800 space-y-2.5">
        <div className="flex items-center justify-between text-[11px]">
          <span className="text-slate-400">Live Input Meter (RMS {audioDiagnostics.rms.toFixed(4)} · Peak {audioDiagnostics.peak.toFixed(3)})</span>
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
            Clap 1 {runtimeState === 'FIRST_CLAP' ? 'Captured!' : 'Waiting'}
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
          <span className="text-[11px] text-slate-300">Test-only mode (verify double-clap without waking tools)</span>
          <input
            type="checkbox"
            checked={calibrationTestOnly}
            onChange={(e) => setCalibrationTestOnly(e.target.checked)}
            className="accent-cyan-500"
          />
        </label>

        {calibrationTestOnly && testWakeCount > 0 && (
          <div className="flex items-center gap-2 p-2 rounded-lg bg-emerald-950/50 border border-emerald-500/40 text-emerald-200 text-[11px]">
            <CheckCircle2 size={14} className="shrink-0" />
            <span>
              Test pair #{testWakeCount} succeeded ({lastPairGapMs} ms gap) — assistant activation skipped in test mode.
            </span>
          </div>
        )}

        {/* Guided 5-Pair Calibration Wizard */}
        <div className="p-2.5 rounded-lg bg-slate-950/80 border border-slate-800 space-y-2">
          <div className="flex items-center justify-between">
            <span className="font-semibold text-[11px] text-indigo-300 flex items-center gap-1">
              <Sparkles size={12} /> Guided Calibration Wizard
            </span>
            {calibrationWizard.phase === 'IDLE' ? (
              <button
                type="button"
                disabled={!isArmed}
                onClick={() => startCalibrationWizard()}
                className="btn-secondary py-1 px-2 text-[10px] disabled:opacity-40"
              >
                Start Calibration
              </button>
            ) : (
              <button
                type="button"
                onClick={() => cancelCalibrationWizard()}
                className="btn-secondary py-1 px-2 text-[10px] text-slate-400"
              >
                Cancel
              </button>
            )}
          </div>
          {calibrationWizard.phase === 'AMBIENT' && (
            <p className="text-[11px] text-amber-300">
              Measuring ambient room noise... keep quiet for {calibrationWizard.ambientSecondsLeft}s.
            </p>
          )}
          {calibrationWizard.phase === 'CLAP_PAIRS' && (
            <p className="text-[11px] text-cyan-300">
              Clap twice at normal distance ({calibrationWizard.pairsCollected}/{calibrationWizard.targetPairs} pairs captured).
            </p>
          )}
          {calibrationWizard.phase === 'DONE' && calibrationWizard.recommendation && (
            <div className="space-y-1.5 text-[11px] text-emerald-300">
              <p>{calibrationWizard.recommendation.diagnosis}</p>
              <button
                type="button"
                onClick={() => applyCalibrationRecommendation()}
                className="btn-primary py-1 px-2.5 text-[11px]"
              >
                Save &amp; Apply Calibrated Thresholds
              </button>
            </div>
          )}
        </div>

        {lastTransients.length > 0 && (
          <div className="space-y-1 max-h-24 overflow-y-auto pt-1 border-t border-slate-800">
            {lastTransients.map((t, idx) => (
              <div key={idx} className="flex justify-between text-[10px] font-mono">
                <span className={t.accepted ? 'text-emerald-400' : 'text-amber-400'}>{t.reason}</span>
                <span className="text-slate-400">
                  SNR {t.snrDb}dB · CF {t.crestFactor} · Pk {t.peak}
                </span>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Live Audio Diagnostics Panel (privacy-preserving) */}
      <div className="p-3 rounded-xl bg-slate-900/80 border border-slate-800 space-y-2">
        <div className="flex items-center justify-between">
          <button
            type="button"
            onClick={() => setShowDiagnostics((v) => !v)}
            className="font-semibold text-[11px] text-cyan-300 flex items-center gap-1 cursor-pointer"
          >
            <Activity size={12} /> Audio Diagnostics {showDiagnostics ? '▾' : '▸'}
          </button>
          <button
            type="button"
            onClick={handleExportDiagnostics}
            className="btn-secondary py-0.5 px-2 text-[10px]"
          >
            <Download size={10} /> Export JSON
          </button>
        </div>
        {exportNotice && <p className="text-[10px] text-emerald-400">{exportNotice}</p>}
        {showDiagnostics && (
          <div className="grid grid-cols-2 gap-x-3 gap-y-1 text-[10px] font-mono text-slate-300 bg-slate-950/70 p-2 rounded-lg border border-slate-800">
            <div>Device: <span className="text-white">{audioDiagnostics.deviceLabel}</span></div>
            <div>Track: <span className={audioDiagnostics.trackState === 'live' ? 'text-emerald-400' : 'text-amber-400'}>{audioDiagnostics.trackState}{audioDiagnostics.trackMuted ? ' (muted)' : ''}</span></div>
            <div>Rate: <span className="text-white">{audioDiagnostics.sampleRate} Hz</span></div>
            <div>FPS / Frames: <span className="text-white">{audioDiagnostics.framesPerSec}/s ({audioDiagnostics.frameCount})</span></div>
            <div>Last Frame: <span className="text-white">{audioDiagnostics.msSinceLastFrame !== null ? `${audioDiagnostics.msSinceLastFrame} ms` : 'n/a'}</span></div>
            <div>SNR / Crest: <span className="text-white">{audioDiagnostics.snrDb} dB / {audioDiagnostics.crestFactor}</span></div>
            <div>Gate / Cooldown: <span className="text-white">{audioDiagnostics.gated ? 'GATED' : 'open'} / {audioDiagnostics.inCooldown ? 'active' : 'ready'}</span></div>
            <div>STT / WakeWord: <span className="text-white">{audioDiagnostics.sttSupported ? 'STT ok' : 'Text only'} · {audioDiagnostics.wakeWordStatus}</span></div>
            <div className="col-span-2 truncate">
              Last Reject: <span className="text-amber-300">{audioDiagnostics.lastRejectionReason || 'none'}</span>
            </div>
            {audioDiagnostics.lastWakeTimestamp && (
              <div className="col-span-2 truncate">
                Last Wake: <span className="text-emerald-300">{audioDiagnostics.lastWakeSource} @ {audioDiagnostics.lastWakeTimestamp}</span>
              </div>
            )}
            {audioDiagnostics.lastError && (
              <div className="col-span-2 text-rose-400 break-words">
                Error: {audioDiagnostics.lastError}
              </div>
            )}
          </div>
        )}
      </div>

      {/* Tunable Sensitivity, Timing, Capture Processing & Wake Word */}
      <div className="p-3 rounded-xl bg-slate-900/80 border border-slate-800 space-y-2.5">
        <div>
          <div className="flex justify-between text-[11px] mb-1">
            <span>Clap Sensitivity</span>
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

        {/* Standby Microphone Processing Toggles */}
        <div className="grid grid-cols-3 gap-1.5 text-[10px]">
          <label className="flex items-center gap-1 cursor-pointer bg-slate-950/60 px-2 py-1 rounded border border-slate-800">
            <input
              type="checkbox"
              checked={Boolean(prefs.clap_echo_cancellation)}
              onChange={(e) => updatePrefs({ clap_echo_cancellation: e.target.checked })}
              className="accent-cyan-500"
            />
            AEC
          </label>
          <label className="flex items-center gap-1 cursor-pointer bg-slate-950/60 px-2 py-1 rounded border border-slate-800">
            <input
              type="checkbox"
              checked={Boolean(prefs.clap_auto_gain)}
              onChange={(e) => updatePrefs({ clap_auto_gain: e.target.checked })}
              className="accent-cyan-500"
            />
            AGC
          </label>
          <label className="flex items-center gap-1 cursor-pointer bg-slate-950/60 px-2 py-1 rounded border border-slate-800">
            <input
              type="checkbox"
              checked={Boolean(prefs.clap_noise_suppression)}
              onChange={(e) => updatePrefs({ clap_noise_suppression: e.target.checked })}
              className="accent-cyan-500"
            />
            NS
          </label>
        </div>

        {/* Wake Word Opt-In */}
        <label className="flex items-start gap-2 cursor-pointer text-[11px] bg-slate-950/60 p-2 rounded-lg border border-slate-800">
          <input
            type="checkbox"
            checked={Boolean(prefs.wake_word_enabled)}
            onChange={(e) => updatePrefs({ wake_word_enabled: e.target.checked })}
            className="mt-0.5 accent-cyan-500"
          />
          <span>
            Enable &ldquo;{prefs.wake_word || 'hey jarvis'}&rdquo; wake word while mic armed
            <span className="block text-[10px] text-slate-400">
              Uses browser SpeechRecognition (vendor service disclosure) when supported.
            </span>
          </span>
        </label>

        {/* Preferred Name & Assistant Tone */}
        <div className="grid grid-cols-2 gap-2">
          <input
            type="text"
            placeholder="Preferred name (optional)"
            className="input text-[11px] py-1 px-2 bg-slate-950 border-slate-800"
            value={prefs.preferred_name || ''}
            onChange={(e) => updatePrefs({ preferred_name: e.target.value || null })}
          />
          <select
            aria-label="Assistant tone"
            className="select text-[11px] py-1 px-2 bg-slate-950 border-slate-800"
            value={prefs.tone_style || 'WARM'}
            onChange={(e) => updatePrefs({ tone_style: e.target.value as 'WARM' | 'FORMAL' | 'DIRECT' })}
          >
            <option value="WARM">Tone: Warm</option>
            <option value="DIRECT">Tone: Direct</option>
            <option value="FORMAL">Tone: Formal</option>
          </select>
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
            Chime: {prefs.quiet_mode ? 'Muted' : 'On'}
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
          Single claps, fan noise, speech, and hidden tabs will not trigger wake events. Claps never authorize financial writes without your confirmation.
        </span>
      </div>
    </div>
  );
}
