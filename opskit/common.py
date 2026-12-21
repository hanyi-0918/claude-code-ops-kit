"""Shared helpers: where the data lives, time formatting, safe JSONL append.

Every tool in this kit reads and writes under one folder, ``OPSKIT_HOME``
(default ``~/.ops-kit``). Point it somewhere else to try the demo without
touching your real data::

    OPSKIT_HOME=/tmp/opskit-demo python3 demo/make_demo_data.py

Standard library only, Python 3.9+.
"""
from __future__ import annotations

import datetime as dt
import html
import json
import os
import re

KEY_RE = re.compile(r"[^A-Za-z0-9_.:-]+")


def home() -> str:
    """Root folder for all kit data."""
    return os.path.expanduser(os.environ.get("OPSKIT_HOME") or "~/.ops-kit")


def path(*parts: str) -> str:
    p = os.path.join(home(), *parts)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    return p


def now() -> dt.datetime:
    """Current local time. Set OPSKIT_NOW=2026-01-15T09:00 to freeze the clock (demo / tests)."""
    fixed = os.environ.get("OPSKIT_NOW")
    if fixed:
        return parse_ts(fixed)
    return dt.datetime.now().astimezone().replace(microsecond=0)


def parse_ts(x) -> dt.datetime | None:
    """datetime / epoch seconds / ISO string / None -> aware local datetime."""
    if x is None or x == "":
        return None
    if isinstance(x, dt.datetime):
        d = x
    elif isinstance(x, (int, float)):
        d = dt.datetime.fromtimestamp(x)
    else:
        s = str(x).strip()
        if s == "now":
            return now()
        d = dt.datetime.fromisoformat(s.replace("Z", "+00:00"))
    if d.tzinfo is None:
        d = d.astimezone()
    return d.astimezone().replace(microsecond=0)


def iso(x) -> str | None:
    d = parse_ts(x)
    return d.isoformat() if d else None


def clean_key(k) -> str:
    """Counter / error keys: only [A-Za-z0-9_.:-], at most 48 chars.

    This is the privacy rule of the whole kit: keys are *types* of things
    ("film:no_usable_frame"), never names of things (a file, a person, a chat).
    """
    return KEY_RE.sub("_", str(k)).strip("_")[:48] or "unknown"


def clean_text(s, limit: int = 160) -> str:
    s = " ".join(str(s or "").split())
    return s if len(s) <= limit else s[: limit - 1] + "…"


def append_jsonl(file: str, row: dict) -> None:
    """Append one JSON line. One write() call so concurrent writers don't interleave lines."""
    os.makedirs(os.path.dirname(file), exist_ok=True)
    line = json.dumps(row, ensure_ascii=False, separators=(", ", ": ")) + "\n"
    fd = os.open(file, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
    try:
        os.write(fd, line.encode("utf-8"))
    finally:
        os.close(fd)


def read_jsonl(file: str) -> list[dict]:
    """Read a JSONL file, skipping lines that don't parse (a half-written line never breaks a report)."""
    rows = []
    if not os.path.exists(file):
        return rows
    with open(file, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                rows.append(json.loads(line))
            except ValueError:
                continue
    return rows


def write_atomic(file: str, text: str) -> None:
    os.makedirs(os.path.dirname(file), exist_ok=True)
    tmp = file + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(text)
    os.replace(tmp, file)


def esc(s) -> str:
    return html.escape(str(s if s is not None else ""))


def ago(d: dt.datetime | None, ref: dt.datetime | None = None) -> str:
    if not d:
        return "—"
    s = int(((ref or now()) - d).total_seconds())
    if s < 60:
        return "刚刚"
    if s < 3600:
        return f"{s // 60} 分钟前"
    if s < 86400:
        return f"{s // 3600} 小时前"
    return f"{s // 86400} 天前"


def fmt_dur(sec) -> str:
    if sec is None:
        return "—"
    sec = float(sec)
    if sec < 60:
        return f"{sec:.0f} 秒"
    if sec < 3600:
        return f"{sec / 60:.1f} 分钟"
    return f"{sec / 3600:.1f} 小时"


PAGE_CSS = """
:root{--bg:#f6f7f9;--card:#fff;--ink:#1d2330;--mute:#6b7280;--line:#e5e7eb;--ok:#16a34a;--warn:#d97706;--crit:#dc2626;--acc:#4f46e5}
@media (prefers-color-scheme: dark){:root{--bg:#15171c;--card:#1e2128;--ink:#e8eaf0;--mute:#9aa1ad;--line:#2c313b}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:14px/1.55 -apple-system,BlinkMacSystemFont,"PingFang SC","Noto Sans SC",sans-serif}
main{max-width:1100px;margin:0 auto;padding:22px 26px 60px}
h1{font-size:20px;margin:0 0 4px}h2{font-size:15px;margin:26px 0 10px}
.sub{color:var(--mute);font-size:12.5px}
.card{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:14px 16px;margin:10px 0}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(210px,1fr));gap:10px}
.kpi b{display:block;font-size:24px}.kpi span{color:var(--mute);font-size:12px}
table{width:100%;border-collapse:collapse;font-size:13px}th,td{text-align:left;padding:7px 8px;border-bottom:1px solid var(--line);vertical-align:top}
th{color:var(--mute);font-weight:500;font-size:12px}
.pill{display:inline-block;padding:1px 8px;border-radius:99px;font-size:12px;border:1px solid var(--line)}
.ok{color:var(--ok)}.warn{color:var(--warn)}.crit{color:var(--crit)}.mute{color:var(--mute)}
.pill.ok{background:rgba(22,163,74,.1);border-color:rgba(22,163,74,.3)}
.pill.warn{background:rgba(217,119,6,.1);border-color:rgba(217,119,6,.3)}
.pill.crit{background:rgba(220,38,38,.1);border-color:rgba(220,38,38,.3)}
.bar{height:8px;border-radius:4px;background:var(--line);overflow:hidden}.bar i{display:block;height:100%;background:var(--acc)}
a{color:var(--acc);text-decoration:none}
.spark{display:flex;gap:2px;align-items:flex-end;height:28px}.spark i{width:7px;border-radius:2px;background:var(--acc);opacity:.75}
.spark i.f{background:var(--crit);opacity:1}
"""


def page(title: str, body: str, data: dict | None = None, extra_css: str = "", script: str = "") -> str:
    """Wrap a page. ``data`` is embedded as JSON in <script id=data> so the app can read badges from it."""
    blob = json.dumps(data or {}, ensure_ascii=False).replace("</", "<\\/")
    return (
        "<!doctype html><html lang=zh-CN><head><meta charset=utf-8>"
        "<meta name=viewport content='width=device-width,initial-scale=1'>"
        f"<title>{esc(title)}</title><style>{PAGE_CSS}{extra_css}</style></head><body><main>"
        f"{body}</main><script id=data type=application/json>{blob}</script>"
        f"<script>{script}</script></body></html>"
    )
