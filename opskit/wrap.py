#!/usr/bin/env python3
"""Run any command and record it in the run ledger, without touching the command.

Good for launchd jobs and shell scripts you don't want to edit::

    python3 -I opskit/wrap.py --task player-keepopen -- /bin/sh -c 'pgrep -xq MyPlayer || open -g -j -a MyPlayer'

Records status (exit 0 = ok, else fail), start, end, duration and the exit code
as an error *type* (``exit_2``). The command's output is passed through
untouched and never stored in the ledger. The wrapper exits with the
command's own exit code, so launchd still sees the real result.
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from opskit import ledger  # noqa: E402
from opskit.common import now  # noqa: E402


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Run a command and log it to the run ledger.")
    ap.add_argument("--task", required=True)
    ap.add_argument("--trigger", default="launchd")
    ap.add_argument("--timeout", type=float, help="kill after N seconds and log error type 'timeout'")
    ap.add_argument("cmd", nargs=argparse.REMAINDER)
    a = ap.parse_args(argv)
    cmd = a.cmd[1:] if a.cmd[:1] == ["--"] else a.cmd
    if not cmd:
        ap.error("give the command after --")
    started = now()
    errors = {}
    try:
        code = subprocess.run(cmd, timeout=a.timeout).returncode
        if code:
            errors[f"exit_{code}"] = 1
    except subprocess.TimeoutExpired:
        code, errors = 124, {"timeout": 1}
    except OSError:
        code, errors = 127, {"cannot_start": 1}
    ledger.log(a.task, "ok" if code == 0 else "fail", started, now(), errors=errors, trigger=a.trigger)
    return code


if __name__ == "__main__":
    sys.exit(main())
