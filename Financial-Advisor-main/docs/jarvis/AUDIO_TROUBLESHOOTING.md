# JARVIS V2 — Audio Signal Pipeline & Troubleshooting Guide

## 1. Browser Capture & Double-Clap DSP Architecture
1. Microphone capture **always starts OFF** on sign-in and requires explicit user consent (`Voice & Diag` -> consent checkbox -> **Enable Microphone & Arm Standby**).
2. By default (`clap_echo_cancellation=false`, `clap_auto_gain=false`, `clap_noise_suppression=false`), standby capture avoids browser AEC/AGC suppression that otherwise attenuates short hand claps. Toggle AEC/AGC/NS in **Voice & Diag** if your hardware differs.
3. **Pulled AudioWorklet Graph**:
   - `MediaStreamAudioSourceNode` -> `AudioWorkletNode('clap-processor')` -> `GainNode(gain=0)` -> `AudioContext.destination`.
   - The zero-gain sink keeps Chromium/Edge/Chrome pulling `process()` frames reliably without emitting microphone audio to speakers.
   - `clap-processor.js` tags every 512-sample mono chunk with monotonic `frameSeq`, `sampleIndex`, and `sampleRate` so inter-clap intervals derive from sample capture time `(sampleIndex / sampleRate) * 1000`.
4. **Context Resume & No-Frame Watchdog**:
   - `await ctx.resume()` is verified (`ctx.state === 'running'`).
   - If the `AudioWorklet` loads cleanly yet delivers zero frames within `850ms`, a watchdog switches cleanly to `AnalyserNode` (`getFloatTimeDomainData`).
   - JARVIS transitions to `ARMED` **only after** live track + running `AudioContext` + incoming PCM frames are verified.

## 2. Guided Calibration & Audio Diagnostics
Open **Voice & Diag** (`Ctrl+J` -> `Voice & Diag`) to inspect:
- Active input device label + switcher (`enumerateDevices()`)
- Track live/muted/ended state, sample rate, context state (`running`/`suspended`), capture mode (`worklet`/`analyser`), FPS / total frame count, ms since last frame
- Real-time RMS, Peak, Noise Floor, SNR dB, Crest Factor, active gate, cooldown, last rejection reason (`peak_too_quiet`, `low_snr`, `low_crest_factor_rejected`, `sustained_sound_rejected`, `clipped_input_rejected`, `debounce_echo_ignored`, `pair_too_fast`, `mic_gated_during_speech_or_hidden_tab`)
- Export JSON diagnostics button (contains no raw PCM recordings)

## 3. Common Failure Symptoms & Fixes
| Symptom | What Diagnostics Shows | Resolution |
| :--- | :--- | :--- |
| Browser pauses claps on tab switch | `runtimeState = PAUSED` | Return tab to focus; browser suspends background capture automatically. Use `desktop-agent --clap-wake` for minimized/closed browser wake. |
| Built-in laptop mic misses claps | `peak_too_quiet` or `low_snr` | Turn off AEC/AGC toggles, run **Start Calibration** (4s ambient + 5 pairs), or raise Sensitivity slider (`0.70–0.85`). |
| AudioWorklet yields `0` frames | Mode auto-switches to `analyser` | Automatic fallback handles restricted Web Audio environments; check OS privacy settings if `frameCount` stays `0`. |
| Autoplay policy blocks context | `contextState = suspended` / `ERROR` | Click **Reconnect Mic** inside the HUD to resume `AudioContext` on user gesture. |
| SpeechRecognition unavailable | `STT unsupported` in Diagnostics | Full text input, double-clap overlay wake, and visual approvals remain 100% functional without browser speech APIs. |
