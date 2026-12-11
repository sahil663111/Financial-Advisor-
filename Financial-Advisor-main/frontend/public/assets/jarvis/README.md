# Local JARVIS avatar assets

`executive-assistant.glb` is a real self-contained glTF 2.0 binary: skinned suited human, facial morphs, 30 baked body/finger clips, desk and hinged laptop. `manifest.json` records actual capabilities, file hash, source hash, bone/morph mapping, clip durations, anchors and payload metrics. No hosted asset service is used at runtime.

Human base: Microsoft Rocketbox Business Male 01, Copyright (c) 2020 Microsoft, MIT. **Retain LICENSE-Rocketbox.md when redistributing.** The converted source was published by Shapeweld under the same license. Props/motion are locally authored; the face is a licensed existing character, not an exclusive new likeness.

Rebuild from frontend with `node scripts/build-jarvis-assets.mjs path/to/rocketbox-business-male-01.vrm`; run `node --test tests/jarvis-avatar.test.mjs` afterward. The source archive is deliberately not duplicated in the runtime bundle.

See repository `docs/jarvis/avatar/` for provenance, architecture, exact test evidence and limitations. Browser TTS lip motion is approximate. Premium contact cleanup, original reference sheets and chart-target pointing remain incomplete. Do not represent this asset as having passed all artistic or physical-device acceptance gates.
