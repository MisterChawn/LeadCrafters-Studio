"""`lcs` — the LeadCrafters Studio command line. Run `lcs <command> --help` for details.

Nothing here posts, uploads, emails or spends money. Approval (`lcs approve`) is the only way into Latest Content.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import platform
import re
import shutil
import subprocess
import sys
from pathlib import Path


def _now() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def _studio():
    from .studio import Studio
    return Studio()


def _print(obj, as_json: bool) -> None:
    if as_json:
        print(json.dumps(obj, indent=2, ensure_ascii=False, default=str))


def _slug(title: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:60]


def open_folder(path: Path) -> None:
    sysname = platform.system()
    cmd = ["open", str(path)] if sysname == "Darwin" else ["explorer", str(path)] if sysname == "Windows" else ["xdg-open", str(path)]
    if shutil.which(cmd[0]):
        subprocess.Popen(cmd)
    else:
        print(path)


# ---------------------------------------------------------------- commands

def cmd_doctor(a):
    from . import integrations
    print("Integration check (real renders and measurements; evidence in Studio/Reports/integration/latest/):")
    r = integrations.run(only=a.only)
    print(f"\nOverall: {r['overall']}")
    return 0 if r["overall"] == "PASS" else 1


def cmd_setup(a):
    st = _studio()
    from . import ideas, metrics
    n = ideas.seed(st.s, st.today())
    tpl = metrics.template(st.p.data / "templates/metrics-template.csv")
    env = st.p.root / ".env"
    if not env.exists() and (st.p.root / ".env.example").exists():
        shutil.copyfile(st.p.root / ".env.example", env)
    missing = [x for x in ("vendor/lemo-opuscar", "vendor/video-shotcraft", "node_modules") if not (st.p.root / x).exists()]
    print(f"Folders ready under {st.p.root}")
    print(f"Database: {st.p.db.relative_to(st.p.root)} · seed ideas added: {n} · metrics template: {tpl.relative_to(st.p.root)}")
    if missing:
        print(f"Missing: {', '.join(missing)} → run  bash scripts/setup.sh  (fetches pinned tools; no global installs)")
    print("Next: lcs doctor   ·   lcs dashboard")
    return 0


def cmd_pilot(a):
    if getattr(a, "lemo", False):
        from . import lemo_pilot
        if getattr(a, "draft", False):
            r = lemo_pilot.draft(); print(json.dumps(r, indent=1)); return 0 if r["checks_pass"] else 1
        r = lemo_pilot.build(rerender=a.rerender)
        print(json.dumps({k: r["qa"]["checks"][k]["pass"] for k in r["qa"]["checks"]}, indent=1))
        return 0 if r["qa"]["pass"] else 1
    from . import pilot
    r = pilot.build(rerender_opuscar=a.rerender_opuscar)
    print(json.dumps({"version": r["version"], "review": r["review"], "qa_pass": r["qa"]["pass"]}, indent=2))
    return 0 if r["qa"]["pass"] else 1


def cmd_scout(a):
    from . import scout
    st = _studio()
    if a.check_sources:
        prov = scout.RSSProvider(st.p.root / "config/sources.json")
        items, errors = prov.fetch()
        print(f"read {len(items)} items; {len(errors)} sources failed")
        for e in errors:
            print(f"  ✗ {e['source']}: {e['error']}")
        return 0 if not errors else 1
    prov = scout.FixtureProvider(Path(a.fixtures)) if a.fixtures else scout.RSSProvider(st.p.root / "config/sources.json")
    d = scout.run(st.s, prov, st.today(), st.p.research, now=_now())
    print(f"{len(d['signals'])} relevant signals (UK {d['by_region']['uk']}, global {d['by_region']['global']}) from {d['items_fetched']} items")
    for e in d["errors"]:
        print(f"  could not read {e['source']}: {e['error']}")
    return 0


def cmd_shortlist(a):
    st = _studio()
    rows = st.s.ideas() if a.all else st.s.ideas("shortlisted")
    if a.json:
        _print(rows, True)
    else:
        for r in rows:
            print(f"{r['score']:>3}  {r['status']:<12} {r['id']:<22} {r['title']}")
    return 0


def cmd_week(a):
    from . import brief, ideas
    st = _studio()
    day = dt.date.fromisoformat(a.date) if a.date else st.today()
    if not a.date and day.weekday() != 0:
        day = day + dt.timedelta(days=7 - day.weekday())     # mid-week: plan next week, never past days
    plan = ideas.plan_week(st.s, day, replan=a.replan)
    note = brief.week_note(st.p, st.s, day)
    if a.json:
        _print(plan, True)
    else:
        for c in plan:
            print(f"{c['day']}  {c['format']:<9} {c.get('title') or c['idea_id']}")
        print(f"\nSaved: {note.relative_to(st.p.root)}")
    return 0


def cmd_create(a):
    from .contracts import validate
    st = _studio()
    row = st.s.q("SELECT * FROM ideas WHERE {scope} AND id = ?", (a.idea_id,))
    if not row:
        print(f"No idea {a.idea_id!r}. See `lcs shortlist --all`.")
        return 1
    i = dict(row[0])
    slug = _slug(i["title"])
    proj = st.p.projects / slug
    proj.mkdir(parents=True, exist_ok=True)
    b = {"schema": "ContentBrief/v1", "brandId": st.s.brand_id, "workspaceId": st.s.workspace_id, "id": f"brief-{slug}",
         "ideaId": i["id"], "title": i["title"], "format": i["format"], "pillar": i["pillar"] or "", "score": i["score"],
         "claims": [], "hooks": [], "label": "Concept demo", "audience": "UK small service businesses (public description)"}
    validate(b)
    f = proj / "brief.json"
    if not f.exists():
        f.write_text(json.dumps(b, indent=2, ensure_ascii=False), "utf-8")
    st.conn.execute("UPDATE ideas SET status='in_production' WHERE id=? AND brand_id=? AND workspace_id=?", (i["id"], *st.s.scope))
    print(f"Project: {proj.relative_to(st.p.root)}\nBrief:   {f.relative_to(st.p.root)}")
    print("Next: open Claude Code in this folder (`claude`; the Head of Content is the default agent) and say:\n"
          f'  "Produce {i["title"]} from {f.relative_to(st.p.root)}"')
    return 0


def cmd_render(a):
    if a.project in ("from-enquiry-to-booked", "pilot"):
        return cmd_pilot(argparse.Namespace(rerender_opuscar=False, lemo=False, rerender=False))
    if a.project == "enquiry-desk":
        return cmd_pilot(argparse.Namespace(rerender_opuscar=False, lemo=True, rerender=False))
    print(f"No render pipeline for {a.project!r} yet. Each new piece gets one from the animation engineer "
          "(engine/lcstudio/pilot.py is the reference pipeline).")
    return 1


def cmd_inspect(a):
    from . import export, qa
    target = Path(a.path).resolve()
    if target.is_dir():
        pkg = export.Package.from_dir(target)
        try:
            rep = export.verify_package(pkg, expect_frames=a.frames)
            print("package: PASS")
        except export.ExportError as e:
            print(f"package: FAIL — {e}")
            return 1
        video = pkg.reel
    else:
        video = target
    out = Path(a.out) if a.out else video.parent / f"{video.stem} QA"
    r = qa.run_qa(video, out, expect_frames=a.frames or 0, audio_event_frame=a.audio_frame)
    for k, c in r["checks"].items():
        if a.frames is None and k in ("frame_count", "duration"):
            continue
        print(f"  {'PASS' if c['pass'] else 'FAIL'}  {k}: {c.get('detail', {kk: v for kk, v in c.items() if kk != 'pass'})}")
    print(f"evidence: {out}")
    return 0


def cmd_revise(a):
    st = _studio()
    proj = st.p.projects / a.project
    if not proj.is_dir():
        print(f"No project {a.project!r} in Studio/Projects")
        return 1
    f = proj / "revisions.json"
    revs = json.loads(f.read_text("utf-8")) if f.exists() else []
    revs.append({"at": _now().isoformat(timespec="seconds"), "by": "Sam", "note": a.note, "status": "open"})
    f.write_text(json.dumps(revs, indent=2, ensure_ascii=False), "utf-8")
    print(f"Noted ({len(revs)} revision notes). Ask the Head of Content to action it: claude --agent head-of-content")
    return 0


def cmd_approve(a):
    from . import export
    st = _studio()
    if a.dir:
        review_dir = Path(a.dir).resolve()
        title = a.title
    else:
        base = st.p.review / a.title
        vers = sorted(d.name for d in base.glob("v[0-9]*") if d.is_dir())
        if not vers:
            print(f"Nothing to approve in {base}")
            return 1
        review_dir = base / (a.version or vers[-1])
        title = a.title
    try:
        r = export.approve_and_save(st.p, review_dir, title)
    except export.ExportError as e:
        print(f"Not saved: {e}")
        return 1
    print(("Saved for upload: " if r["created"] else "Already saved (same files): ") + r["path"])
    if a.open:
        open_folder(Path(r["path"]))
    return 0


def cmd_export(a):
    from . import export
    st = _studio()
    rows = export.latest_folders(st.p, a.limit)
    if not rows:
        print("Latest Content is empty. Approve something first: lcs approve \"<title>\"")
        return 0
    for f in rows:
        print(f"{f.parent.name} / {f.name}")
    if a.open:
        open_folder(rows[0])
    return 0


def cmd_metrics_import(a):
    from . import metrics
    st = _studio()
    r = metrics.import_csv(st.s, Path(a.csv))
    if r["errors"]:
        print("Nothing imported. Fix these lines and try again:")
        for e in r["errors"]:
            print("  " + e)
        return 1
    print(f"Imported {r['imported']} rows")
    return 0


def cmd_report(a):
    from . import brief
    st = _studio()
    day = dt.date.fromisoformat(a.date) if a.date else st.today()
    out = brief.friday_report(st.p, st.s, day)
    print(out.read_text("utf-8") if not a.quiet else out)
    return 0


def cmd_brief(a):
    from . import brief
    st = _studio()
    out = brief.daily_brief(st.p, st.s, dt.date.fromisoformat(a.date) if a.date else st.today())
    print(out.read_text("utf-8"))
    return 0


def cmd_schedule(a):
    from . import scheduler
    st = _studio()
    if a.action == "tick":
        try:
            res = scheduler.tick(st.conn, st.runners(), now=_now(), data_dir=st.p.data)
        except scheduler.Locked as e:
            print(f"skipped: {e}")
            return 0
        for r in res:
            print(json.dumps(r))
        return 0
    if a.action == "status":
        _print(scheduler.status(st.conn, st.p.root, _now()), True)
        return 0
    if a.action in ("pause", "resume"):
        scheduler.set_paused(st.p.data, a.action == "pause")
        print("Paused: scheduled jobs will not run until `lcs schedule resume`." if a.action == "pause" else "Resumed.")
        return 0
    if a.action == "run-now":
        if a.job not in st.runners():
            print(f"choose a job: {', '.join(st.runners())}")
            return 1
        print(st.runners()[a.job](_now()))
        return 0
    if a.action in ("install", "uninstall"):
        fn = scheduler.install if a.action == "install" else scheduler.uninstall
        plan = fn(st.p.root, apply=a.apply)
        if not a.apply:
            print(f"DRY RUN — nothing changed. This is what `lcs schedule {a.action} --apply` would do on {plan['system']}:\n")
        for path, text in plan.get("files", {}).items():
            print(f"--- {path}\n{text}")
        for path in plan.get("remove_files", []):
            print(f"remove {path}")
        for c in plan.get("commands", []):
            print("$ " + " ".join(c))
        if plan.get("note"):
            print(f"\nNote: {plan['note']}")
        print("\nInstalled." if plan.get("applied") else "")
        return 0
    return 1


def cmd_dashboard(a):
    from . import dashboard
    dashboard.serve(port=a.port, open_browser=not a.no_browser)
    return 0


def cmd_ask(a):
    st = _studio()
    r = st.ask(" ".join(a.question))
    print(r["answer"] or f"Saved ({r['id']}). {r['how']}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="lcs", description="LeadCrafters Studio")
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("doctor", help="test every integration for real (PASS/BLOCKED/FAILED)"); s.add_argument("--only", nargs="*"); s.set_defaults(fn=cmd_doctor)
    s = sub.add_parser("setup", help="create folders, database, seed ideas, metrics template"); s.set_defaults(fn=cmd_setup)
    s = sub.add_parser("pilot", help="build the pilot reel into For Review"); s.add_argument("--rerender-opuscar", action="store_true")
    s.add_argument("--lemo", action="store_true", help="the Lemo Opuscar remake (Studio/Projects/enquiry-desk)"); s.add_argument("--rerender", action="store_true", help="with --lemo: render the picture again"); s.add_argument("--draft", action="store_true", help="with --lemo: a quick draft of the whole reel (no motion blur) for checking story and timing")
    s.set_defaults(fn=cmd_pilot)
    s = sub.add_parser("scout", help="run today's research now"); s.add_argument("--fixtures"); s.add_argument("--check-sources", action="store_true"); s.set_defaults(fn=cmd_scout)
    s = sub.add_parser("shortlist", help="ideas scoring 75+"); s.add_argument("--all", action="store_true"); s.add_argument("--json", action="store_true"); s.set_defaults(fn=cmd_shortlist)
    s = sub.add_parser("week", help="plan five posts (next week if run mid-week)"); s.add_argument("--date"); s.add_argument("--replan", action="store_true"); s.add_argument("--json", action="store_true"); s.set_defaults(fn=cmd_week)
    s = sub.add_parser("create", help="start a project from an idea"); s.add_argument("idea_id"); s.set_defaults(fn=cmd_create)
    s = sub.add_parser("render", help="render a project"); s.add_argument("project"); s.set_defaults(fn=cmd_render)
    s = sub.add_parser("inspect", help="QA a video or a review folder"); s.add_argument("path"); s.add_argument("--frames", type=int); s.add_argument("--audio-frame", type=int); s.add_argument("--out"); s.set_defaults(fn=cmd_inspect)
    s = sub.add_parser("revise", help="record a change request"); s.add_argument("project"); s.add_argument("--note", required=True); s.set_defaults(fn=cmd_revise)
    s = sub.add_parser("approve", help="Approve & save for upload"); s.add_argument("title"); s.add_argument("version", nargs="?"); s.add_argument("--dir"); s.add_argument("--open", action="store_true"); s.set_defaults(fn=cmd_approve)
    s = sub.add_parser("export", help="list Latest Content (newest first)"); s.add_argument("--open", action="store_true"); s.add_argument("--limit", type=int, default=20); s.set_defaults(fn=cmd_export)
    s = sub.add_parser("metrics-import", help="import a metrics CSV"); s.add_argument("csv"); s.set_defaults(fn=cmd_metrics_import)
    s = sub.add_parser("report", help="Friday report for the week containing --date"); s.add_argument("--date"); s.add_argument("--quiet", action="store_true"); s.set_defaults(fn=cmd_report)
    s = sub.add_parser("brief", help="daily brief"); s.add_argument("--date"); s.set_defaults(fn=cmd_brief)
    s = sub.add_parser("schedule", help="studio clock: install|uninstall|status|pause|resume|run-now|tick")
    s.add_argument("action", choices=["install", "uninstall", "status", "pause", "resume", "run-now", "tick"]); s.add_argument("job", nargs="?")
    s.add_argument("--apply", action="store_true", help="really change the OS scheduler (default is a dry run)"); s.set_defaults(fn=cmd_schedule)
    s = sub.add_parser("dashboard", help="open the local dashboard"); s.add_argument("--port", type=int, default=8765); s.add_argument("--no-browser", action="store_true"); s.set_defaults(fn=cmd_dashboard)
    s = sub.add_parser("ask", help="Ask the Head of Content"); s.add_argument("question", nargs="+"); s.set_defaults(fn=cmd_ask)
    return ap


def main(argv: list[str] | None = None) -> int:
    a = build_parser().parse_args(argv)
    return a.fn(a) or 0


if __name__ == "__main__":
    sys.exit(main())
