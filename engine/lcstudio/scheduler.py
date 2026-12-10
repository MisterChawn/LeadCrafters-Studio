"""The studio clock. All times are Europe/London wall-clock times (BST/GMT handled by zoneinfo).

    research  daily   06:30   lcs scout (UK small business + global marketing feeds)
    brief     daily   07:00   daily brief in Studio/Reports/daily/
    week      Monday  07:30   five-post week plan
    report    Friday  17:00   Friday report + scorecard

The OS scheduler (systemd user timer / launchd agent / Windows Task Scheduler) only runs `lcs schedule tick`
every 10 minutes. `tick` decides what is due, so the rules live here and are tested with a fake clock:
- idempotent: each job runs once per period (idempotency key "job:YYYY-MM-DD", or "job:YYYY-Www");
- catch-up the same day only (laptop asleep at 06:30 → research runs when it wakes, not tomorrow's twice);
- a lock stops two ticks overlapping; a lock older than 2 hours is treated as crashed and replaced;
- failures retry on later ticks, at most 3 attempts per period;
- `pause` writes a flag file; ticks then do nothing until `resume`.
Nothing is installed in the OS until Sam runs `lcs schedule install --apply` (plain `install` is a dry run).
"""
from __future__ import annotations

import contextlib
import datetime as dt
import json
import os
import platform
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable
from zoneinfo import ZoneInfo

LONDON = ZoneInfo("Europe/London")
MAX_ATTEMPTS = 3
LABEL = "uk.leadcrafters.studio"


@dataclass(frozen=True)
class Job:
    name: str
    hour: int
    minute: int
    weekday: int | None = None      # Monday = 0 … Sunday = 6; None = daily
    weekly_key: bool = False

    def period(self, local: dt.datetime) -> str:
        if self.weekly_key:
            y, w, _ = local.date().isocalendar()
            return f"{y}-W{w:02d}"
        return local.date().isoformat()

    def due_at(self, local_day: dt.date) -> dt.datetime | None:
        if self.weekday is not None and local_day.weekday() != self.weekday:
            return None
        return dt.datetime(local_day.year, local_day.month, local_day.day, self.hour, self.minute, tzinfo=LONDON)


JOBS = (Job("research", 6, 30), Job("brief", 7, 0), Job("week", 7, 30, weekday=0, weekly_key=True), Job("report", 17, 0, weekday=4, weekly_key=True))


class Locked(Exception):
    pass


@contextlib.contextmanager
def lock(path: Path, stale_after_s: float = 7200, clock: Callable[[], float] = time.time):
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        try:
            age = clock() - path.stat().st_mtime
        except FileNotFoundError:
            age = stale_after_s + 1
        if age <= stale_after_s:
            raise Locked(f"another tick is running (lock {age:.0f} s old)")
        path.unlink(missing_ok=True)
        fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    os.write(fd, str(os.getpid()).encode())
    os.close(fd)
    try:
        yield
    finally:
        path.unlink(missing_ok=True)


def due_jobs(now: dt.datetime, conn) -> list[tuple[Job, str]]:
    if now.tzinfo is None:
        raise ValueError("now must be timezone-aware")
    local = now.astimezone(LONDON)
    out = []
    for j in JOBS:
        at = j.due_at(local.date())
        if at is None or local < at:
            continue
        key = f"{j.name}:{j.period(local)}"
        row = conn.execute("SELECT status, detail FROM job_runs WHERE idem_key = ?", (key,)).fetchone()
        if row is None:
            out.append((j, key))
        elif row["status"] == "failed" and json.loads(row["detail"] or "{}").get("attempts", 1) < MAX_ATTEMPTS:
            out.append((j, key))
    return out


def tick(conn, runners: dict[str, Callable[[dt.datetime], str]], *, now: dt.datetime, data_dir: Path,
         clock: Callable[[], float] = time.time) -> list[dict]:
    """Run every job that is due and not yet done for its period. Returns what happened."""
    if (data_dir / "runtime" / "paused").exists():
        return [{"job": "*", "status": "paused"}]
    results = []
    with lock(data_dir / "runtime" / "scheduler.lock", clock=clock):
        for job, key in due_jobs(now, conn):
            prev = conn.execute("SELECT detail FROM job_runs WHERE idem_key = ?", (key,)).fetchone()
            attempts = json.loads(prev["detail"] or "{}").get("attempts", 0) + 1 if prev else 1
            conn.execute("INSERT INTO job_runs(idem_key, job, period, started_at, status, detail) VALUES (?,?,?,?,?,?) "
                         "ON CONFLICT(idem_key) DO UPDATE SET started_at=excluded.started_at, status='running', detail=excluded.detail",
                         (key, job.name, key.split(":", 1)[1], now.isoformat(timespec="seconds"), "running", json.dumps({"attempts": attempts})))
            try:
                msg = runners[job.name](now)
                status, detail = "done", {"attempts": attempts, "result": str(msg)[:500]}
            except Exception as e:  # noqa: BLE001 — record and retry later; never crash the OS timer
                status, detail = "failed", {"attempts": attempts, "error": f"{type(e).__name__}: {str(e)[:400]}"}
            conn.execute("UPDATE job_runs SET status=?, finished_at=?, detail=? WHERE idem_key=?",
                         (status, now.isoformat(timespec="seconds"), json.dumps(detail), key))
            results.append({"job": job.name, "key": key, "status": status, **detail})
    return results


def next_runs(now: dt.datetime) -> dict[str, str]:
    local = now.astimezone(LONDON)
    out = {}
    for j in JOBS:
        for add in range(0, 8):
            day = local.date() + dt.timedelta(days=add)
            at = j.due_at(day)
            if at and at > local:
                out[j.name] = at.isoformat(timespec="minutes")
                break
    return out


# ------------------------------------------------------------------ OS integration

def _lcs_cmd(root: Path) -> list[str]:
    exe = root / ".venv" / ("Scripts/lcs.exe" if os.name == "nt" else "bin/lcs")
    return [str(exe), "schedule", "tick"] if exe.exists() else [sys.executable, "-m", "lcstudio.cli", "schedule", "tick"]


def plan_install(root: Path) -> dict:
    """What `install --apply` would write and run. Pure: no side effects."""
    cmd = _lcs_cmd(root)
    system = platform.system()
    env = f"LCS_ROOT={root}"
    if system == "Linux":
        d = Path.home() / ".config/systemd/user"
        service = (f"[Unit]\nDescription=LeadCrafters Studio tick\n\n[Service]\nType=oneshot\nEnvironment=\"{env}\"\n"
                   f"WorkingDirectory={root}\nExecStart=" + " ".join(f'"{c}"' for c in cmd) + "\n")
        timer = ("[Unit]\nDescription=LeadCrafters Studio clock (every 10 min)\n\n[Timer]\nOnCalendar=*:0/10\nPersistent=true\n\n"
                 "[Install]\nWantedBy=timers.target\n")
        return {"system": system, "files": {str(d / "lcstudio.service"): service, str(d / "lcstudio.timer"): timer},
                "commands": [["systemctl", "--user", "daemon-reload"], ["systemctl", "--user", "enable", "--now", "lcstudio.timer"]],
                "uninstall": [["systemctl", "--user", "disable", "--now", "lcstudio.timer"]], "note": "Runs while you are logged in. For runs when logged out: loginctl enable-linger $USER (optional)."}
    if system == "Darwin":
        plist_path = Path.home() / f"Library/LaunchAgents/{LABEL}.plist"
        args = "".join(f"<string>{c}</string>" for c in cmd)
        plist = (f'<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">\n'
                 f'<plist version="1.0"><dict><key>Label</key><string>{LABEL}</string><key>ProgramArguments</key><array>{args}</array>'
                 f'<key>EnvironmentVariables</key><dict><key>LCS_ROOT</key><string>{root}</string></dict>'
                 f'<key>WorkingDirectory</key><string>{root}</string><key>StartInterval</key><integer>600</integer><key>RunAtLoad</key><true/>'
                 f'<key>StandardErrorPath</key><string>{root}/Studio/Data/runtime/launchd.err.log</string></dict></plist>\n')
        return {"system": system, "files": {str(plist_path): plist},
                "commands": [["launchctl", "load", "-w", str(plist_path)]], "uninstall": [["launchctl", "unload", "-w", str(plist_path)]],
                "note": "Runs while you are logged in; catches up when the Mac wakes."}
    if system == "Windows":
        tr = " ".join(f'"{c}"' for c in cmd)
        return {"system": system, "files": {},
                "commands": [["schtasks", "/Create", "/F", "/SC", "MINUTE", "/MO", "10", "/TN", "LeadCrafters Studio", "/TR", tr]],
                "uninstall": [["schtasks", "/Delete", "/F", "/TN", "LeadCrafters Studio"]], "note": "Runs while you are logged in."}
    return {"system": system, "files": {}, "commands": [], "uninstall": [], "note": f"{system} not supported; run `lcs schedule tick` from your own scheduler."}


def install(root: Path, *, apply: bool) -> dict:
    plan = plan_install(root)
    plan["applied"] = False
    if not apply:
        return plan
    for path, text in plan["files"].items():
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        Path(path).write_text(text, "utf-8")
    for c in plan["commands"]:
        subprocess.run(c, check=True)
    (root / "Studio/Data/runtime").mkdir(parents=True, exist_ok=True)
    (root / "Studio/Data/runtime/installed.json").write_text(json.dumps({"system": plan["system"], "files": list(plan["files"]),
                                                                          "at": dt.datetime.now(dt.timezone.utc).isoformat()}), "utf-8")
    plan["applied"] = True
    return plan


def uninstall(root: Path, *, apply: bool) -> dict:
    plan = plan_install(root)
    out = {"system": plan["system"], "remove_files": list(plan["files"]), "commands": plan["uninstall"], "applied": False}
    if apply:
        for c in plan["uninstall"]:
            subprocess.run(c, check=False)
        for f in plan["files"]:
            Path(f).unlink(missing_ok=True)
        (root / "Studio/Data/runtime/installed.json").unlink(missing_ok=True)
        out["applied"] = True
    return out


def set_paused(data_dir: Path, paused: bool) -> None:
    flag = data_dir / "runtime" / "paused"
    flag.parent.mkdir(parents=True, exist_ok=True)
    if paused:
        flag.write_text(dt.datetime.now(dt.timezone.utc).isoformat(), "utf-8")
    else:
        flag.unlink(missing_ok=True)


def status(conn, root: Path, now: dt.datetime) -> dict:
    inst = root / "Studio/Data/runtime/installed.json"
    last = [dict(r) for r in conn.execute("SELECT job, period, status, started_at, finished_at, detail FROM job_runs ORDER BY started_at DESC LIMIT 12")]
    return {"installed": json.loads(inst.read_text("utf-8")) if inst.exists() else None,
            "paused": (root / "Studio/Data/runtime/paused").exists(), "next": next_runs(now), "recent": last}
