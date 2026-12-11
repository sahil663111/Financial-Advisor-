# Asset provenance and rights

## Human character

- Author/rightsholder: Microsoft, Rocketbox avatar team; Copyright (c) 2020 Microsoft.
- Selected source: Business Male 01 from [Microsoft Rocketbox](https://github.com/microsoft/Microsoft-Rocketbox), converted from its facial FBX to VRM by [Shapeweld](https://shapeweld.com/free-vrm-models/rocketbox-business-male-01).
- Download: `https://shapeweld.com/media/vrm/rocketbox-business-male-01/rocketbox-business-male-01.zip?v=20261124`.
- Source license: [MIT](https://github.com/microsoft/Microsoft-Rocketbox/blob/master/LICENSE.md). Full notice ships beside the runtime model as `frontend/public/assets/jarvis/LICENSE-Rocketbox.md`.
- The source page expressly identifies the converted model as MIT. The archive contains the same license notice. MIT permits modification, commercial use and redistribution with the copyright and permission notice retained. No paid service, runtime account or likeness/voice cloning was used.
- Modifications: retain 13 named facial targets, remove VRM behavior extension, preserve glTF skin/PBR materials, bake new body/finger motion, integrate original laptop/desk and named sockets. Runtime uses ordinary Three.js GLTFLoader; no VRM dependency.
- This is a licensed existing fictional human base, not a newly commissioned exclusive face. Do not describe it as an original bespoke character. No claim of exclusive identity rights is made.

The first engineering pass used Business Male 06. It was replaced with Business Male 01 for the suited appearance. Only the final model is a runtime asset.

## Original additions

The desk, laptop shell, keyboard, touchpad, sockets, hinge, animation curves and constrained arm/finger baking were authored locally in `frontend/scripts/build-jarvis-assets.mjs` for this repository. They are not downloaded motion-capture clips. The combined GLB is a derivative including Microsoft's MIT material; retain the full bundled notice when distributing it. No additional third-party animation or prop license is needed.

## Reproduction

1. Obtain the source archive above and retain its license; extract the VRM to a local temporary directory. Do not execute anything from an asset archive.
2. In `frontend`, run `npm ci`, then `node scripts/build-jarvis-assets.mjs path/to/rocketbox-business-male-01.vrm`.
3. The script writes a self-contained `public/assets/jarvis/executive-assistant.glb` and manifest, including source/output SHA-256, real clip durations, rig/morph mappings, socket names, triangles and byte count.
4. Run `node --test tests/jarvis-avatar.test.mjs`. It checks actual binary integrity, clip channels, rig and sockets and plays real animations in a Three.js mixer.

The source and ZIP are ignored to avoid duplicate binary delivery. The final 9,797,700-byte GLB is committed as a real binary, not an empty file, LFS pointer or runtime hotlink. All runtime assets are served locally. Art-reference screenshots use synthetic test data only.
