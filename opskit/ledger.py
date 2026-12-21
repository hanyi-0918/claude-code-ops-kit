#!/usr/bin/env python3
"""run ledger: one JSON line per run of every unattended job.

Why: each job used to write its own log in its own format, so "did last night
go well?" meant opening six files. Now every job appends one line to
``$OPSKIT_HOME/runs.jsonl`` and the dashboard reads only that file.

Row format (v1)::

    {"v": 1, "task": "rotate-covers", "status": "ok|fail|skipped",
     "started": ISO, "ended": ISO, "duration_s": 1012.0,
     "counts": {"items_ok": 1511, "items_failed": 2},
     "errors": {"item:no_usable_frame": 2},
     "dry_run": false, "trigger": "launchd|scheduled|manual", "host": "..."}

Rules
- **Counts and error types only.** Keys are cleaned to ``[A-Za-z0-9_.:-]`` (max 48
  chars), values must be numbers. There is no free-text field, so a file name,
  a person's name or a chat line has nowhere to go.
- **Logging never breaks the job.** ``log()`` swallows every exception, prints one
  warning to stderr and returns False.

From Python::

    from opskit import ledger
    ledger.log("rotate-covers", "ok", started, ended,
               counts={"items_ok": 1511}, errors={"item:no_usable_frame": 2})

From a shell script or a Claude Code scheduled task (last step of the prompt)::

    python3 -I opskit/ledger.py log --task nightly-sort --status ok \\
        --started 2026-01-15T02:42:00 --ended now --count moved=2 --error login_expired=1

    python3 -I opskit/ledger.py tail -n 5
"""
from __future__ import annotations

import argparse
import os
import socket
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from opskit.common import append_jsonl, clean_key, iso, parse_ts, path, read_jsonl  # noqa: E402

STATUSES = ("ok", "fail", "skipped")


def ledger_file() -> str:
    return os.environ.get("RUN_LEDGER_FILE") or path("runs.jsonl")


def _nums(d) -> dict:
    out = {}
    for k, v in (d or {}).items():
        if isinstance(v, bool) or not isinstance(v, (int, float)):
            continue
        out[clean_key(k)] = v
    return out


def make_row(task, status, started=None, ended=None, counts=None, errors=None,
             dry_run=False, trigger="manual") -> dict:
    if status not in STATUSES:
        raise ValueError(f"status must be one of {STATUSES}")
    s, e = parse_ts(started), parse_ts(ended)
    dur = round((e - s).total_seconds(), 1) if s and e else None
    return {
        "v": 1,
        "task": clean_key(task),
        "status": status,
        "started": iso(s),
        "ended": iso(e),
        "duration_s": dur,
        "counts": _nums(counts),
        "errors": _nums(errors),
        "dry_run": bool(dry_run),
        "trigger": clean_key(trigger),
        "host": clean_key(socket.gethostname().split(".")[0]),
    }


def log(task, status, started=None, ended=None, counts=None, errors=None,
        dry_run=False, trigger="manual") -> bool:
    """Append one run. Never raises: a broken ledger must not fail the job that called it."""
    try:
        append_jsonl(ledger_file(), make_row(task, status, started, ended, counts, errors, dry_run, trigger))
        return True
    except Exception as exc:  # noqa: BLE001
        print(f"[run-ledger] warning: could not write ({type(exc).__name__}); the job itself is fine", file=sys.stderr)
        return False


def runs(task: str | None = None) -> list[dict]:
    rows = [r for r in read_jsonl(ledger_file()) if r.get("v") == 1]
    return [r for r in rows if task is None or r.get("task") == task]


def _kv(items) -> dict:
    out = {}
    for it in items or []:
        if "=" not in it:
            raise SystemExit(f"expected key=number, got {it!r}")
        k, v = it.split("=", 1)
        out[k] = float(v) if "." in v else int(v)
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Append to / read the run ledger.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    lg = sub.add_parser("log", help="append one run")
    lg.add_argument("--task", required=True)
    lg.add_argument("--status", required=True, choices=STATUSES)
    lg.add_argument("--started")
    lg.add_argument("--ended", default="now")
    lg.add_argument("--count", action="append", metavar="KEY=N")
    lg.add_argument("--error", action="append", metavar="TYPE=N")
    lg.add_argument("--dry-run", action="store_true")
    lg.add_argument("--trigger", default="manual")
    tl = sub.add_parser("tail", help="print the last rows")
    tl.add_argument("-n", type=int, default=10)
    tl.add_argument("--task")
    a = ap.parse_args(argv)

    if a.cmd == "log":
        ok = log(a.task, a.status, a.started, a.ended, _kv(a.count), _kv(a.error), a.dry_run, a.trigger)
        print("logged" if ok else "not logged (see warning)")
        return 0  # exit 0 either way: never fail the caller
    for r in runs(a.task)[-a.n:]:
        errs = ",".join(f"{k}={v}" for k, v in r.get("errors", {}).items()) or "-"
        print(f"{(r.get('started') or '?')[:16]}  {r['task']:<24} {r['status']:<7} "
              f"{r.get('duration_s') or '-':>8}s  errors: {errs}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
