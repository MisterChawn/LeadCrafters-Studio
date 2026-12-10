# QA report: pilot "From Enquiry to Booked"

**Spec:** 26 s · 1080×1920 · 30 fps · exactly 780 frames · H.264 yuv420p · fast start. Earshot click at the booking save, verified by Librosa within ±2 frames. Muted copy, cover, caption and two alternate openings. Labelled "Concept demo" (capability not yet confirmed).

## Tools that made it (from the release manifest)
| Tool | What it made |
|---|---|
| **Lemo Opuscar** (its own `render(t)` page → `core/render/video.mjs` workflow) | The driveway sweep: top-down block paving, rotary cleaner, owner and phone (270 frames), plus the cover background |
| **Video Shotcraft** (shot cards applied in Remotion) | `line-carry-transition` (send button → CRM card), `shot-transitions` style C portal wipe (CRM card → chat), SpeedBlur and easing curves |
| **Earshot** | `booking-click.wav` (pro_click/soft, seed 7) |
| **Librosa** | Click onset measured on the decoded master |
| **Remotion / FFmpeg** | UI scenes, type, layout and timing (from `story.json`); muxing, AAC and QA |

## Automated QA on the decoded master (every build)
Spec, frame count (780), duration (picture and container 26.000 s), fast start, full decode, no unintended black or frozen frames (reading holds at 11.4–13.5 s, 14.2–16.3 s and 23–26 s are declared, and kept alive with a slow push), no bright pixels outside the safe area, **click alignment error 0.0 ms** at frame 524 (17.467 s), and a muted copy with no audio stream and 780 frames. **All PASS on v01, v02 and v03.**

## Independent review (frames, sheet and transition strips only, scored 1–5)
| | v01 | v02 | v03 |
|---|---|---|---|
| Hook (0–3 s) | 4 | 4 | 4 |
| Clarity of the story | 5 | 5 | 5 |
| Motion quality | 4 | 4 | 4 |
| Brand | 5 | 5 | 5 |
| Honesty and labels | 4 | 4 | **5** |
| Legibility | 4 | 4 | 4 |
| Ending | 5 | 5 | 5 |
| **Verdict** | revise | revise | **pass → Sam** |

### Fixes found and made
| Build | At | Issue | Fix |
|---|---|---|---|
| pre-v01 | 0:09–0:13 | Orphan words in chat bubbles; dead space in the chat | Wider bubbles; tighter chat card |
| pre-v01 | 0:23 | Tagline orphan ("work.") | Three deliberate lines, with "while you work." in gold |
| pre-v01 | throughout | Demo label at 26 px, below the legibility floor | 30 px |
| pre-v01 | 0:17 | Click 43 ms late (Remotion's AAC priming) | Own audio bed plus FFmpeg mux: 0.0 ms |
| pre-v01 | 0:11–0:16 | Reading holds detected as frozen frames | Slow 1.035× push across the holds |
| pre-v01 | 0:16–0:20 | Chat and diary overlapped; diary peeked behind the phone; gold line drawn over the UI | Clean exit and entry; diary dims to 10%; UI fades under the line |
| v01 | 0:04.2 | Lifted "Front window clean" pill half-covered the £25 price | Price fades out as the pill lifts |
| v02 | 0:20–0:23 | "Concept demo" label disappeared while the mock "New job booked" banner was on screen | Label stays on until the banner fades |

### Still for a human (cannot be proven from stills)
- Real-time smoothness: watch on a phone, at full speed.
- On-screen text read-through (no OCR on this machine). The copy comes from one source file, `story.json`.
- Listening: one quiet click at 0:17, no other sound. Muted viewing must still tell the story.

### Reviewer's notes for Sam (taste, not defects)
- Micro-labels ("LEADCRAFTERS CRM", "STATUS", "Sample availability") are small by design (24–28 px). They read as interface texture, and the story never depends on them.
- The chat card is mostly empty for about 1 s while "typing" (0:10–0:11). This is intentional breathing room, but it could be cut by 10 frames if you want it faster.
- Openings B and C are in the review folder for comparison. A tested better in my view, because it names the moment.
