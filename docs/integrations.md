# Integrations — versions, licences, evidence

Re-run at any time with **`lcs doctor`**: each component is exercised for real and reported as **PASS**, **BLOCKED** (a prerequisite is missing, so it could not be tested) or **FAILED** (it ran and the result was wrong). Evidence is written to `Studio/Reports/integration/latest/` (renders, frame strips, measurements, `integration-report.json`); every run is appended to `Studio/Reports/integration/history.jsonl`.

## Result of the last run (cloud build machine, 10 Dec 2026)

| Component | Status | What was actually tested | Key measurements |
|---|---|---|---|
| **FFmpeg** 8.1.4 (static, GPL) | PASS | Encoded a 1080×1920 test pattern, probed it, decoded every frame; checked libx264, AAC, blackdetect, freezedetect, ebur128, loudnorm, tile, drawtext | 30 frames, decode clean |
| **Remotion** 4.0.484 + FFmpeg | PASS | Rendered `IntegrationRemotionSmoke`, probed, decoded, compared first/last frame | 1080×1920, h264, yuv420p, **45 frames, picture 1.500 s**, decode clean, frames change over time |
| **Video Shotcraft** @24243ef | PASS | Loaded `SKILL.md` (name `video-shotcraft`), recorded the shot reference `references/shots/transition/line-carry-transition.md` (sha256 prefix `9713a493ec37da5b`, 125 cards in library), rendered `IntegrationShotcraft` built to that card, inspected 6 test frames | 120 frames; gold carried line present while the camera pans (10,304 → 10,888 gold px at f40/f55); camera moved (mean diff 2.32); frame content visible at f110 (5,888 bright px) |
| **Lemo Opuscar** @439b98a | PASS | Used its own workflow (page exposing `window.DUR`, `render(t)`, `READY` → `core/render/video.mjs`) to render an original 1 s motion study, then played it straight into a Remotion composition that continues the same final frame | Study 30 frames 1080×1920. **Seam pixel difference** at the Opuscar→Remotion cut: mean abs **0.188** /255 (tolerance 1.5), 99.9th percentile 7 (tolerance 24) — no visible seam |
| **Earshot** v1.0.0 @7a7f7c5 | PASS | `earshot make "soft confirmation click for a UI button" --sound pro_click/soft --seed 7 --mono`, then `earshot measure --json` | 0.047 s, peak −1.4 dBFS, true peak −1.0 dBTP, attack 1 ms, decay 19 ms, 0 clipped samples. Non-musical single transient |
| **Librosa** 0.11.0 @af8c839 | PASS | Loaded the Earshot click, built a 1.5 s clip with **0.75 s leading silence**, found the active interval from RMS energy (hop 64, −30 dB) and the onset; repeated after an AAC encode/decode | Expected onset 0.75202 s; measured 0.75202 s (WAV error **0.0 ms**, tolerance 5 ms); after AAC 0.75202 s (error **0.0 ms**, tolerance 66.7 ms = 2 frames). Active interval 0.7507–0.7667 s |
| **Claude Code agents** 2.1.341 | PASS | `claude --help` lists `--agent <agent>` and the `agent` setting; `.claude/settings.json` sets `"agent": "head-of-content"`; 11 agent files present | No model call was made to verify (that would use Sam's plan); verified from the CLI and settings |

**Pilot-specific evidence** (on the decoded master, every build): the booking click lands on frame 524 with **0.0 ms** error (tolerance ±2 frames = ±66.7 ms); 780 frames; 26.000 s; faststart; no unintended black or frozen frames; no bright pixels outside the safe area; muted copy has no audio stream. See `Studio/Projects/from-enquiry-to-booked/releases/vNN/qa/qa-report.json`.

## Pinned versions (`vendor.lock.json`)

| Source | Pin | Licence | Notes |
|---|---|---|---|
| github.com/lemomo-ai/lemo-opuscar | `439b98af08b04400f8fd8a8dd19cd773c0c96532` | Code **MIT**; docs **CC BY-NC 4.0** plus an extra permission to follow and adapt the docs for your own films, commercial and client films included; **films you make are yours** | Commercial use of the docs inside a *product or service* needs a licence from LemoLab (lemomo.studio@gmail.com). So the CRM/product path disables it (`crm.LEMO_ALLOWED_IN_CRM_MODE = False`). LeadCrafters making its own marketing films is covered. Lemo's docs are not copied into this repository (vendor/ is git-ignored) |
| github.com/Vincentwei1021/video-shotcraft | `24243efc76d8b73f5d21345f3bd077eb68ad7777` | **Apache-2.0** | Easing curves and SpeedBlur adapted in `remotion/src/lib/` with attribution |
| github.com/librosa/librosa | tag `0.11.0`, `af8c839fb15317fa2712ea66e7a22da6a9267b32` | **ISC** | `main` (1.1.0rc0) requires Python ≥3.13 and conflicted with our 3.11–3.13 range; the release tag is used |
| github.com/Leonxlnx/earshot | tag `v1.0.0`, `7a7f7c5c70d4a763a1eca4b3666af7c77e313f97` | **MIT** | Installed into the project `.venv` with `[measure]` extras |
| Remotion (npm) | 4.0.484 | **Remotion licence**: free for individuals and companies with up to 3 employees; larger companies need a company licence | **Sam to confirm LeadCrafters' headcount.** If above 3, buy a Remotion company licence before commercial use (not purchased; no costs incurred) |
| FFmpeg static build | n8.1.4, sha256 `86c3d853…22b9` | **GPL-3.0** (with libx264) | Used as a separate program (not linked), so the GPL does not reach our code. macOS/Windows: a system FFmpeg is used |
| Inter font | 4.001 | **SIL OFL 1.1** | `Studio/Assets/fonts/OFL-Inter.txt` |
| Python libs | numpy 2.5.5, soundfile 0.14.0, jsonschema 4.26.0, numba 0.68.1 | BSD / MIT | `uv.lock` |

## Failures and how they were handled (honest log)

| What | What happened | Resolution |
|---|---|---|
| librosa `main` | Needed Python ≥3.13; dependency resolution failed | Pinned the 0.11.0 release |
| FFmpeg download | The BtbN URL moved (404), johnvansickle.com is blocked by this machine's network | FFmpeg-Builds n8.1 static build, hash recorded and checked by `scripts/setup.sh` |
| Remotion audio | Its AAC track started **~43 ms late** (encoder priming not compensated) and pads the container (1.557 s for a 1.500 s picture) | Pictures are rendered silent; our own sample-accurate bed + FFmpeg mux. Measured error now 0.0 ms |
| First `lcs doctor` run | 5 of 7 checks failed. They were bugs in the checker (wrong probe key, Lemo takes a page *folder*, Earshot output flag), and the Remotion container padding above | Fixed; all 7 pass. The padding is now reported, and the check measures the video stream |
| Live research feeds | This build machine's network blocks the feed hosts, so live RSS fetching could not be tested here | Parser and pipeline are tested with local fixture feeds. **On Sam's machine run `lcs scout --check-sources`** to verify each feed |
| OCR of on-screen text | Tesseract is not installed | Text is checked from the source fixtures (single source of copy) plus a human read. Listed in each QA report's `human_review` |
| Real-time smoothness | Stills cannot prove smooth motion | Listed for human review: watch on a phone |
