# JARVIS V3 implementation report

## Summary

- Starting commit and branch: clean `main`, `f0c0301` (V2), 11 December 2026.
- Review branch: `codex/jarvis-v3-human-avatar`. The initial avatar slice was captured by a concurrent task's shared-checkout commit `887c69f`; subsequent fixes/evidence are on this review branch. See Git history for the final review commit.
- V2 integration: preserved conversation, microphone consent, clap DSP, wake word, browser voice, financial approval, idempotency, organization scope, UI adapters and timeline. No additional microphone or hosted avatar service.
- User-visible changes: real skinned suited human, wake wave, attentive/speaking gestures, facial expressions, speech-lifecycle mouth approximation, real desk/laptop hinge/keyboard animation, pause/recovery poses, mode/quality/motion settings and WebGL fallback. Generic spending advice now offers analysis and resolves an immediate “Yes, please” through a single-use read-only server reference.
- Overall: **PARTIAL against the complete master specification**. Functional embodiment is implemented; bespoke art, polished contact choreography and external/hardware verification are incomplete. This is not a static character or prerecorded animation demo.

## Asset report

- Character: Microsoft Rocketbox Business Male 01, MIT; local derivative of Shapeweld's VRM conversion. See [provenance and full licensing details](THIRD_PARTY_ASSETS.md). It is a licensed existing fictional human, not a newly commissioned exclusive face.
- Laptop/desk: original local meshes with persistent base, screen, real lid hinge, 48 merged key meshes and named grip/keyboard/touchpad anchors. Never displays financial figures.
- Real clips present: **30 / 31 expanded minimum target names**. Missing: chart-target pointing; no unverified pointing is scheduled. Other advanced motions are procedurally baked rather than artist-cleaned motion capture. Availability does not mean every alternate clip is selected in the default director.
- Morphs: 13 retained targets, five vowel visemes, blink, brow, jaw and smile. Browser TTS timing is approximate, not phoneme-accurate. Silent/text mode has no talking mouth.
- Combined asset: **9,797,700 bytes; 8,071 triangles; five embedded images (four 2048×2048 JPEGs, one 1024×1024 PNG)**. Manifest includes SHA-256 and actual clip metadata. Fifty-two humanoid bones plus original facial/bind rig. No external asset URLs at runtime.
- No empty or placeholder GLB is shipped. Missing art deliverables: original exclusive character design, reference sheets A–E, contact cleanup, premium face/hand polish and chart-target gesture. See [animation limitations](ANIMATION_LIBRARY.md).

## Feature acceptance

| Feature | Implemented | Verification method | Result | Limitations |
|---|---|---|---|---|
| Real human avatar | Yes | Actual GLB, skin/morph inspection, production Chrome screenshots | PASS functional / PARTIAL art bar | Existing licensed character; not bespoke premium art |
| Greeting wave from wake | Yes | Synthetic WAV through real AudioWorklet/DSP/controller, actual screenshot; real mixer test | PASS synthetic | Cold load may miss full wave window; physical accuracy not established |
| Listening and speaking gestures | Yes | Real mixer/body clips, browser listening/wave frame | PARTIAL | Live natural speech cadence not independently verified |
| Lip sync / voice lifecycle | Yes, approximation | Correlated start/end/cancel/stale-ID tests and morph values | PASS unit / PARTIAL voice | No PCM or phoneme timestamps; live speech not run |
| Laptop opening and typing | Yes | Real mixer, hinge recovery, live backend task with synthetic latency, screenshot | PASS functional / PARTIAL visual | Lid occludes some finger contact; no exact lift/grasp/IK contact sign-off |
| Approval wait and completion | Yes | Real isolated proposal, UI approval and exact-once expense read-back; receipt tests | PASS tested flow | Browser reject/expiry/provider-failure variants still need separate coverage |
| Error/cancel/interruption | Yes | Unit/reducer/mixer, existing backend cancellation/security regressions | PARTIAL | Full live voice barge-in and failure UX not independently exercised |
| Fallback/reduced motion/mobile | Yes | Actual context loss and 360px/desktop browser tests; reduced-motion mixer | PASS tested portions | Screen-reader and representative physical devices not tested |
| Physical double clap | Existing V2 path preserved | No physical recording/capture attempted | BLOCKED_EXTERNAL | PHYSICAL_TEST_REQUIRED |
| Wake word / live STT/TTS | Existing V2 path preserved | Parsing/provider unit coverage only | NOT_RUN live | Requires consented target browser/device and provider |
| Paired desktop companion | Preserved | Existing unavailable/security backend tests | NOT_RUN live | No paired authorized desktop agent |

The final browser JSON and screenshots in [evidence](evidence/) are the authority for individual browser results. Earlier intermediate failures prompted actual follow-up, proxy, streaming and chart-receipt fixes; they are not silently counted as passes.

## Tests and performance

Commands were executed in the actual repository. Python's existing `.venv` launcher pointed to an unavailable Store Python, so a working Python 3.12.6 executable was used with the original site-packages and repository-local isolated `.avatar-test-deps`. Missing test/graph dependencies were installed there, without altering the application virtual environment or dependency files.

| Command | Evidence/result |
|---|---|
| `npm ci --no-audit --no-fund` | PASS: 520 pinned frontend packages. Required outside sandbox after an OS mkdir permission error. Node 20.18 emits an engine warning for eslint-visitor-keys requiring 20.19+; no unrelated package upgrades. |
| `node --test tests/utils.test.mjs tests/jarvis.test.mjs` before changes | PASS: 5 baseline tests |
| `node --test tests/jarvis-avatar.test.mjs tests/jarvis.test.mjs tests/utils.test.mjs` | PASS: 13 tests; [log](evidence/frontend-tests.txt) |
| `python -m pytest tests -q --disable-warnings` | PASS: 50 tests, including two new conversation tests; [log](evidence/backend-tests.txt). 1667 existing/dependency deprecation warnings in that run. Initial missing-LangChain run was 47/48; after installing required graph dependencies the full suite passed. |
| `npx eslint src/lib/jarvis/avatar src/components/jarvis/avatar src/contexts/JarvisContext.tsx src/components/jarvis/JarvisOverlay.tsx src/lib/jarvis/api.ts src/lib/jarvis/actions.ts src/lib/jarvis/audio/providers.ts scripts/build-jarvis-assets.mjs tests/jarvis-avatar.test.mjs tests/e2e_jarvis_avatar.mjs` | PASS after correcting an unused authoring variable and test-loader module naming |
| `npx tsc --noEmit` | PASS |
| `NEXT_PUBLIC_API_URL=http://127.0.0.1:8013 npm run build` | PASS: all 50 static routes; [production log](evidence/production-build.txt). Sandbox CSS worker failed; the normal build outside sandbox passed. |
| `node tests/e2e_jarvis_avatar.mjs` | Actual Chrome against production Next and real FastAPI with isolated in-memory DB. See [browser JSON](evidence/browser-results.json) for final results/timings. |

Browser: Chrome 144.0.7559.133, headless on this Windows laptop; software WebGL allowed. Viewports: 1366×768, 360×800, 1920×1080. Synthetic WAV is generated by the existing V2 test helper. Test credentials/accounts and amounts are synthetic, not real user data. The optional three-second tool delay exists only in `scripts/serve_avatar_test.py` and is explicitly declared in the browser evidence.

GitHub Actions: **NOT_RUN for this task**; workflow now includes avatar unit/asset checks and browser assertions/artifacts. No push was performed and no remote CI success is claimed. CI's existing test environment includes MONGODB_URI; local tests used explicit isolated values.

Performance: read `metrics` in the final browser JSON. The three-minute pass samples real wall-clock frame intervals, CPU render submission, geometry/texture counts and draw calls. Those measurements apply only to this headless session; they do not establish integrated-GPU or mobile targets. CPU utilization, GPU timing, heap retention, cold-load budgets and before/after command-latency comparison are **NOT_RUN**. Initial one-frame/100 FPS counters were invalid and replaced; they must not be used as performance evidence.

## Acceptance-test matrix

`PASS` below is limited to the named method; a unit test never establishes physical or visual realism.

| ID | Status | Evidence / remaining work |
|---|---|---|
| A01 | PASS | Hash, GLB, real clip channels/rig/morph/socket checks |
| A02–A03 | PASS unit | Activation dedup and ignored calibration; synthetic actual wake browser |
| A04–A07 | PASS unit / PARTIAL live | Utterance IDs, cancellation, stale callbacks and silent lips; live audio barge-in pending |
| A08–A12 | PASS logic | Approval/completion distinctions, failed/queued receipts, cancellation; full browser failure variants pending |
| A13–A16 | PASS unit/mixer | Duplicate/run correlation, fast finish and safe prop recovery |
| A17 | PARTIAL | Missing required capability fails loader safely; no separate degraded-asset browser fixture |
| A18 | PASS tested case | Actual WebGL context loss to orb/text; missing-asset browser path not separately injected |
| A19 | PARTIAL | Settings implemented and reduced-motion mixer tested; browser quality/motion combinations pending |
| A20 | PASS unit / PARTIAL browser | Reset clears presentation and async generations; cross-user browser logout replay pending |
| A21 | PARTIAL | UI hide leaves controller mounted; hide during a long task not independently verified |
| A22 | PARTIAL | Light screenshots and three viewport bounds tested; complete dark/high-contrast/hand-framing sign-off pending |
| A23 | PASS unit | Unsafe metadata has no mutation or animation-control path |
| A24 | PASS unit / PARTIAL browser | Bounded cursors, terminal replay and snapshot guards; real reconnect failure injection pending |
| A25 | PASS | Existing backend authorization, idempotency, approval, isolation and financial regression suite |
| A26 | PARTIAL | Modes do not call audio APIs; repeated mode switches not independently browser-tested |
| A27 | PASS | Conversation-only turns do not create work; generic concern now offers analysis first |
| A28–A29 | PASS mixer / PARTIAL visual | Consecutive/safe prop transitions and reduced-motion tested without WebGL |
| A30 | PARTIAL | Explicit cleanup implemented; sustained rendering does not prove repeated-route heap/RAF leak absence |

## Reproduce browser verification

1. Install repository dependencies using its normal toolchain. Use a fresh test environment; never point these tests at production data.
2. Set `NEXT_PUBLIC_API_URL=http://127.0.0.1:8013`, build frontend, start `next start -H 127.0.0.1 -p 3013`.
3. From backend run `python scripts/serve_avatar_test.py`. It binds only localhost and forces an isolated MongoMock database with cloud keys empty. Optional `AVATAR_TEST_DELAY=1` delays the real comparison handler by three seconds for frame inspection.
4. Generate synthetic audio: `python frontend/tests/e2e_jarvis_browser.py --make-wav path/to/clap.wav` (adjust relative path).
5. Launch a **separate test Chrome profile** headlessly with `--remote-debugging-port=9235 --enable-unsafe-swiftshader --use-fake-ui-for-media-stream --use-fake-device-for-media-stream --use-file-for-fake-audio-capture=path/to/clap.wav`. This is synthetic, not microphone validation.
6. In frontend set `AVATAR_TEST_URL`, `AVATAR_CDP_PORT`, optionally `AVATAR_FAKE_AUDIO=1`, `AVATAR_TEST_DELAY=1`, `AVATAR_SUSTAIN_SECONDS=180`; run `node tests/e2e_jarvis_avatar.mjs`. Dedicated profile cookies/header tokens are cleared before a fresh synthetic registration. Artifacts exclude tokens and recordings.

## Remaining limitations and manual verification

- **PHYSICAL_TEST_REQUIRED:** on the target device/browser, open Voice & Diag, explicitly consent, arm microphone, confirm live track/PCM frame counts. Calibrate five pairs in test-only mode first (no greeting). Then test real double claps at roughly 0.5m, 1m and 2m with ordinary room noise. Record activation count, false positives, time to greeting and listening resumption. Do not save ambient recordings.
- Test wake word with trailing command, live greeting/TTS/STT handoff, supported boundary events, barge-in and mute using the real chosen provider; no second recognizer should appear. Browser mouth motion remains approximate.
- Artist review is required for exact lid/finger contact, hand visibility in work framing, premium face/outfit quality, neutral expressions and reference sheets. The current front/side camera still lets the laptop hide parts of the hands.
- A cold first wake can finish speech before the 10 MB model loads; the current bounded greeting window can omit the complete wave. Warm synthetic activation was verified. Original bespoke art and chart-target pointing remain unfinished.
- Validate all browser acceptance variants: proposal correction/rejection/expiry, provider failure, tenant denial, reconnect replay, logout during active tasks, multi-run conversation, keyboard/screen reader, dark/high contrast, hidden-task continuity and repeated renderer lifecycle/memory behavior.
- Run representative physical GPU/mobile performance and before/after command latency. Headless software rendering is supplemental evidence only.
- No paired desktop or live provider test, hosting/deployment, remote CI verification, demonstration video or public push was performed.
