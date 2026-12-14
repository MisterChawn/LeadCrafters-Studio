# LeadCrafters Studio

A local-first AI content department for LeadCrafters. It researches every morning, plans five posts a week, produces premium vertical reels with real motion tools (Video Shotcraft, Lemo Opuscar, Remotion), checks them automatically and by an independent reviewer, and saves approved posts into a dated upload folder. **It never posts anything.** You approve, then you upload.

## Install (once, on your computer)
You need **Git**, **Node.js 20+**, **uv** (Python manager) and, on macOS/Windows, **FFmpeg** (`brew install ffmpeg` / `winget install Gyan.FFmpeg`).

```bash
cd ~/Desktop
git clone https://github.com/misterchawn/leadcrafters-studio.git "Leadcrafters Studio"
cd "Leadcrafters Studio"
bash scripts/setup.sh          # fetches the pinned tools into this folder only (no global installs)
.venv/bin/lcs setup            # folders, database, 30 seed ideas, metrics template, .env
.venv/bin/lcs doctor           # proves every tool works (PASS / BLOCKED / FAILED with evidence)
```
On Windows use `.venv\Scripts\lcs`. Tip: add `.venv/bin` to your PATH so `lcs` works anywhere.

## Every day
- **Dashboard:** `lcs dashboard` opens http://127.0.0.1:8765, with five tabs:
  - **Today:** the day's post, what's waiting for you, the morning brief, and *Open latest folder*.
  - **Ideas:** scored out of 100.
  - **Calendar:** the five-post week.
  - **Review:** watch the post, read the caption, then **Approve & save for upload** or send a change request.
  - **Results:** your imported metrics.
  - **Make:** pick one of the 99 Opuscar styles (posters, stills and each style's demo film with sound), write the hook, script and shots, attach your recordings, hear the Earshot sound kits, see a rough storyboard, then save the request. It's saved privately in `Private/requests/`; then run `claude` and say "Build the request in Private/requests/<name>/request.json".
  - The **Ask the Head of Content** box is on Today.
- **Talk to the department:** run `claude` in this folder. The Head of Content is the default agent and commissions the 10 specialists.
- **Upload:** approved posts land in `Latest Content/<date>/<NN - Title>/` as `01 - Reel.mp4`, `02 - Caption.txt` and `03 - Cover.jpg`. The newest is always at the top. `lcs export --open` opens it.

## The studio clock (optional; off until you turn it on)
| When (UK time) | Job |
|---|---|
| Daily 06:30 | Research (UK small business + global marketing feeds) |
| Daily 07:00 | Daily brief (`Studio/Reports/daily/`) |
| Monday 07:30 | Five-post week plan |
| Friday 17:00 | Friday report and scorecard |

```bash
lcs schedule install          # DRY RUN: shows exactly what would be installed
lcs schedule install --apply  # really install (systemd user timer / launchd / Task Scheduler)
lcs schedule status | pause | resume | run-now research | uninstall --apply
```
Jobs run once per day or week, catch up the same day if the computer was asleep, retry up to 3 times, and never overlap.

## Results
Export metrics by hand from each platform into `Studio/Data/templates/metrics-template.csv`, then run `lcs metrics-import file.csv`. The import is all-or-nothing. Bad rows are listed by line number.

## Folders
| Folder | What's in it |
|---|---|
| `For Review/` | Versions waiting for you, including alternate openings, a muted copy and *How to review.txt* |
| `Latest Content/` | Approved, ready to upload (only *Approve* writes here) |
| `Studio/Assets` | Brand tokens, fonts |
| `Studio/Projects` | One folder per piece |
| `Studio/Research` | Daily digests |
| `Studio/Reports` | Briefs, plans, reports, integration evidence |
| `Studio/Data` | Database, approvals ledger, templates |

## Safety
- The engine never posts, emails, spends money or touches client systems.
- Confidential material stays out of git. **This GitHub repository is public; make it private** (GitHub → Settings → Danger zone → Change visibility).
- Keep private notes in `Private/` (git-ignored).
- The dashboard only listens on your computer and needs a per-session token for every action.

## Docs
- [STATUS.md](STATUS.md): progress, what works, what's next.
- [docs/integrations.md](docs/integrations.md): versions, licences, evidence, failures.
- [docs/qa-pilot.md](docs/qa-pilot.md): pilot QA and independent review.
- [docs/crm.md](docs/crm.md): the future CRM boundary.
- [CLAUDE.md](CLAUDE.md): rules for the AI department.

## Tests
```bash
.venv/bin/python -m pytest          # export, scheduler (fake clock), ideas, contracts + second-brand leak tests, metrics, research, dashboard, end-to-end
node --test tests/booking-flow.test.ts
```
