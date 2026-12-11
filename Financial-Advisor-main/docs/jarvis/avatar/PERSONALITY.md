# Dialogue ownership

V2 remains the single conversation system. Existing deterministic greeting, small talk, spending-advice, authorized follow-up references, corrections and proposal handlers are preserved. `backend/app/jarvis/personality.py` adds concise professional-AI guidance to the existing optional structured planner call. There are no additional provider requests for emotion or animation.

A generic spending concern now offers a focused read-only monthly comparison before running tools. The server stores that single-use offer in the authenticated thread. An immediate “Yes, please” resolves to `expense.compare_monthly`; unrelated turns clear the offer and a pending financial proposal cannot use this path. Explicit category/percentage advice retains the existing grounded read behavior. This closes a gap discovered by the real browser test, where V2 previously treated “Yes, please” as unsupported general chat.

The persona distinguishes verified facts from assumptions, avoids fictional balances, financial guarantees and human-feeling claims, and requires explicit authenticated financial approvals. A conversational “yes”, a clap or a gesture never authorizes a write. Provider unavailability remains visible through the existing V2 fallback, rather than a prerecorded transcript or scripted financial success. Voice languages/capabilities remain those of the selected existing provider.

Rendering ignores generated tone/code/URL/approval flags. Deterministic task and conversation phases select the presentation. Neutral mode changes expression only. No webcam emotion inference, sensitive-attribute inference, voice cloning or new recording is added.
