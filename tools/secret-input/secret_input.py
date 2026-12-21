#!/usr/bin/env python3
"""Give an agent an API key without the agent ever seeing it.

A macOS hidden-input dialog pops up on *your* screen; what you paste goes
straight into the login Keychain (and, if you ask, a chmod-600 .env file).
The agent only ever sees the name, the length and an 8-character fingerprint,
enough to check "is it the same key?", useless for recovering the key.

    secret_input.py set OPENAI_API_KEY [--prompt "..."] [--env-file .env] [--no-keychain]
    secret_input.py check OPENAI_API_KEY          # stored? length + fingerprint
    secret_input.py run OPENAI_API_KEY,OTHER -- python3 my_tool.py
    secret_input.py delete OPENAI_API_KEY

How the value is kept out of sight:
- never printed to stdout / stderr, never in an error message;
- never on a command line (``ps`` can't see it): written to the Keychain
  through ``security -i`` reading from stdin;
- ``run`` puts it in the child's environment only, then ``exec``s.
"""
from __future__ import annotations

import argparse
import hashlib
import os
import re
import subprocess
import sys

PREFIX = "agent-secret:"          # Keychain item name = agent-secret:NAME
ACCOUNT = os.environ.get("USER", "agent")


def fingerprint(v: str) -> str:
    return f"length {len(v)}, sha256:{hashlib.sha256(v.encode()).hexdigest()[:8]}"


def q(s: str) -> str:
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'


def ask(name: str, prompt: str) -> str | None:
    script = f'''
activate
set r to display dialog {q(prompt)} default answer "" with hidden answer ¬
  with title {q("Secure input · " + name)} buttons {{"Cancel", "Save"}} ¬
  default button "Save" cancel button "Cancel" with icon caution giving up after 600
if gave up of r then return "__GAVE_UP__"
return text returned of r
'''
    p = subprocess.run(["osascript", "-e", script], capture_output=True, text=True)
    if p.returncode != 0:
        return None                                   # cancelled; stderr only says "User canceled"
    v = p.stdout.rstrip("\n").strip()
    if v == "__GAVE_UP__":
        print("No input for 10 minutes, gave up.")
        sys.exit(3)
    return v


def kc_set(name: str, v: str) -> None:
    cmd = f"add-generic-password -U -a {q(ACCOUNT)} -s {q(PREFIX + name)} -w {q(v)}\n"
    p = subprocess.run(["security", "-i"], input=cmd, capture_output=True, text=True)
    if p.returncode != 0 or "error" in (p.stdout + p.stderr).lower():
        print("Could not write to the Keychain (output hidden in case it contains the value).")
        sys.exit(4)


def kc_get(name: str) -> str | None:
    p = subprocess.run(["security", "find-generic-password", "-a", ACCOUNT, "-s", PREFIX + name, "-w"],
                       capture_output=True, text=True)
    return p.stdout.rstrip("\n") if p.returncode == 0 else None


def env_write(path: str, name: str, v: str) -> None:
    path = os.path.expanduser(path)
    lines = []
    if os.path.exists(path):
        with open(path) as fh:
            lines = fh.read().splitlines()
    pat = re.compile(rf"^\s*(export\s+)?{re.escape(name)}\s*=")
    val = v if re.fullmatch(r"[A-Za-z0-9_\-./+=:@]+", v) else "'" + v.replace("'", "'\\''") + "'"
    lines = [ln for ln in lines if not pat.match(ln)] + [f"{name}={val}"]
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write("\n".join(lines) + "\n")
    os.chmod(path, 0o600)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("set"); s.add_argument("name"); s.add_argument("--prompt"); s.add_argument("--env-file")
    s.add_argument("--no-keychain", action="store_true")
    sub.add_parser("check").add_argument("name")
    sub.add_parser("delete").add_argument("name")
    r = sub.add_parser("run"); r.add_argument("names"); r.add_argument("argv", nargs=argparse.REMAINDER)
    a = ap.parse_args()

    if a.cmd == "set":
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", a.name):
            sys.exit("NAME: letters, digits and _ only, e.g. OPENAI_API_KEY")
        v = ask(a.name, a.prompt or f"Paste {a.name} (hidden; the agent cannot see it)")
        if not v:
            print("Cancelled or empty, nothing saved."); sys.exit(2)
        where = []
        if not a.no_keychain:
            kc_set(a.name, v); where.append(f"Keychain ({PREFIX}{a.name})")
        if a.env_file:
            env_write(a.env_file, a.name, v); where.append(f"{a.env_file} (mode 600)")
        print(f"Saved {a.name} -> {', '.join(where) or 'nowhere'}; {fingerprint(v)}")
    elif a.cmd == "check":
        v = kc_get(a.name)
        print(f"{a.name}: " + (f"in Keychain, {fingerprint(v)}" if v else "not in Keychain"))
    elif a.cmd == "delete":
        p = subprocess.run(["security", "delete-generic-password", "-a", ACCOUNT, "-s", PREFIX + a.name], capture_output=True)
        print(f"Deleted {a.name}" if p.returncode == 0 else f"{a.name} was not in the Keychain")
    else:
        argv = a.argv[1:] if a.argv[:1] == ["--"] else a.argv
        if not argv:
            sys.exit("run needs a command after --")
        env = dict(os.environ)
        for n in a.names.split(","):
            v = kc_get(n)
            if v is None:
                sys.exit(f"{n} is not in the Keychain; run: set {n}")
            env[n] = v
        os.execvpe(argv[0], argv, env)


if __name__ == "__main__":
    main()
