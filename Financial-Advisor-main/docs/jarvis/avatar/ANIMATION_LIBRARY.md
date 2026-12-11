# Animation and prop library

`public/assets/jarvis/manifest.json` is the authoritative list. Thirty clips have actual baked 30 Hz quaternion tracks on one shared humanoid rig; they are not names pointing at missing files. The original skinned character has 52 mapped humanoid bones plus its facial/bind rig, with articulated hands and fingers. One GLB contains model, embedded textures, clips, desk and laptop. Units are meters, Y up, source forward -Z; the scene is turned by PI for the conversation camera.

| Group | Available clips |
|---|---|
| Rest/wake | idle_breathe_A/B, wake_attention, greet_wave, greet_nod, sleep_goodbye |
| Listen/think | listen_idle, listen_nod, listen_tilt, think_enter, think_idle |
| Speak/gesture | speak_neutral, gesture_open_palm, gesture_two_hand, gesture_precision, gesture_reassure, gesture_question |
| Task/prop | acknowledge_task, laptop_reach_and_open, work_typing_A/B, work_touchpad, work_reading, work_glance_user, work_pause, approval_wait, laptop_close_and_stow |
| Outcome | present_result, concern_recover, cancel_ack |

Thirty of the 31 expanded minimum target names are present. `gesture_point_panel` is intentionally absent: there is no verified chart-space target contract yet. The engine does not point at empty air. Some alternate clips are available for subsequent choreography authoring but are not scheduled automatically; clip availability alone is not proof of a distinct polished semantic performance.

The director crossfades body clips and uses seeded, cooldown-limited gesture selection. Breathe/head motion belongs to the baked body clips; facial targets have a separate owner. An activation UUID triggers at most one wave in an uninterrupted mounted scene. Listening can begin during the wave; real input/Stop interrupts it. Historical activations are not replayed after a delayed remount. A cold asset load longer than the greeting window can miss the full wave; initial controls and greeting text remain functional.

The offline arm solver uses two segment lengths, outward elbow poles and explicit hand orientations. Keyboard keys are merged into one geometry to reduce draw calls. Prop anchors are `leftGrip`, `rightGrip`, `leftKeyboard`, `rightKeyboard`, `touchpad`, `deskRest`, `laptopLidPivot`. The prop is never reparented at runtime: it stays on the desk, slides toward work position and the lid opens to about 105 degrees, making interruption/fast completion safe from orphaned attachments.

This is procedural-baked choreography, not hand-cleaned motion capture. Precise physical finger contact, lid grasp, full lift/hand attachment and perfect prop-contact timing remain a visual-quality limitation. The bundled `laptop_close_and_stow` body clip is complemented by the director-owned real hinge/slide recovery. Only running tool events cause typing; approval/wait/error/cancellation stops it. Long tool steps switch to reading rather than endless typing. Real progress remains in the V2 timeline.

## Face and speech

Thirteen targets are retained: five vowel visemes; left/right brow-down, inner-brow-up; left/right blink; jaw-open; left/right smile. Natural irregular blinks, restrained smiles and a clarification brow are supported. Raw phoneme/PCM timing is unavailable from Browser SpeechSynthesis, so the current mouth layer is a bounded approximation driven strictly by actual `onstart`/end/cancel and correlated utterance IDs. It is **not phoneme-accurate lip sync**. Silent/text mode never moves the mouth as if audio were playing. No additional audio capture is used.

Reduced motion holds a pose and applies short prop fades, with status text retained. Neutral expression suppresses expressive smile/brow choices; it does not change workflow authority. Gesture intensity adjusts body playback speed. Further artist review is required for natural cadence, expression variety and exact contact.
