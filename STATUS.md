# STATUS: LeadCrafters Studio

_Last updated: 10 Dec 2026. Built and verified on a cloud build machine (Linux). Not yet run on Sam's computer._

## Where things are
| Phase | State | Evidence |
|---|---|---|
| 1. Environment + integrations | **Done**: 7/7 PASS | `lcs doctor`; docs/integrations.md; Studio/Reports/integration/latest/ |
| 2. AI department | **Done**: Head of Content (main agent via `.claude/settings.json → agent`) + 10 specialists, each with purpose, inputs, forbidden actions, output schema, example, stop condition and failure response | `.claude/agents/`; `--agent` support verified in Claude Code 2.1.341 |
| 3. Pilot "From Enquiry to Booked" | **Remade in Lemo Opuscar** (replaces the Remotion v03). v04 rendered and passed every automated check, but the independent review sent it back with four framing fixes. Those are fixed in the project and checked on stills; v05 needs a re-render (planned on the Windows PC). | `Studio/Projects/enquiry-desk/`; `For Review/From Enquiry to Booked/v04/` (preview, do not approve) |
| 4. QA loop | **Done for the pilot**: automated QA on decoded output (now also: reading time and text safe area for every opening, Librosa click check); independent review → fixes → re-render | releases/vNN/qa/ |
| 5. Automated engine | **Done** (offline-tested). Live feeds untested here because this machine's network blocks them | 69 Python tests + 6 TS tests |
| 6. File management | **Done**: atomic, idempotent "Approve & save for upload" with London dates | tests/test_export.py (18 tests) |
| 7. CRM-ready | **Interface only** (no live connection, by design) | docs/crm.md, engine/lcstudio/crm.py |

## Decisions I need from Sam (only these)
1. **Creative direction:** watch the v04 Lemo preview (muted first) and send notes. They go into v05 with the four fixes already made.
2. **Is the AI booking assistant live for a real client?** If yes, I switch the label "Concept demo" → "Workflow demo" (one flag in `story.json`).
3. **Make the GitHub repository private.** It is currently **public**. I kept the spec, deliverables, research, reports and data out of it, but agent instructions and engine logic are visible.
4. **Remotion licence:** free up to 3 employees. If LeadCrafters is larger, a company licence is needed before commercial use. Nothing has been bought.
5. **Logo:** the wordmark is a typeset placeholder (Inter + gold bar). Send the real logo file if there is one.
6. **Turn on the studio clock** when ready: `lcs schedule install` (dry run), then `--apply`.

## Honest limitations
- Live research feeds were not reachable from the build machine. Run `lcs scout --check-sources` on your computer. Research is RSS-based and keyword-classified. Turning signals into new ideas is the Head of Content's job in Claude Code; the engine does not call an LLM by itself.
- "Ask the Head of Content" in the dashboard queues questions by default. Set `LCS_ASK_MODE=claude-cli` in `.env` to answer them via your local Claude Code (uses your Claude plan, capped by `LCS_ASK_DAILY_LIMIT`).
- `lcs render` has a full pipeline for the pilot only. New pieces get their composition from the animation engineer, using the pilot pipeline as the template. The engine does not auto-generate finished videos without the department.
- QA cannot OCR on-screen text or judge real-time smoothness; both are flagged for a human check in every QA report.
- Metrics come from CSVs you export by hand. There is no platform API access, by design.
- The scheduler runs only while you are logged in (and catches up the same day when the computer wakes). Missed days are not back-filled.
- Tested on Linux. macOS and Windows installers are generated and unit-tested but not run on those systems.

## Next
1. Move the studio to Sam's Windows PC (Windows installer and a Python mastering step still to write), render v05 there, review, then approve.
2. On Sam's machine: `bash scripts/setup.sh`, `lcs doctor`, `lcs scout --check-sources`.
3. Produce the first planned week (W51) once the direction is approved.

## Render speed (measured in this cloud container, software WebGL, no GPU)
- Full quality (12 motion-blur passes, 1080×1920): about 20 s per frame per worker, 87 min for the 26 s reel on 3 workers.
- Draft still (1 pass): about 2 s per frame, roughly 10× faster. A full draft reel would take about 9 min on 3 workers (estimated from the stills, not yet timed end to end).
- A machine with a GPU should be much faster still; `lcs doctor` will show whether Chromium uses it.
