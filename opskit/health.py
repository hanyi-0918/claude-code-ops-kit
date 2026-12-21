#!/usr/bin/env python3
"""Health board: turns runs.jsonl + tasks.json into "is everything OK?".

``tasks.json`` (in $OPSKIT_HOME) says what *should* happen; the ledger says what
*did* happen. The gap between the two is what you need to look at::

    {"tasks": [
      {"id": "rotate-covers", "name": "每晚换封面", "runner": "launchd",
       "label": "com.example.rotate-covers",           # optional: read `launchctl list`
       "at": "03:40", "every_h": 24,                    # when it runs / how often
       "slo": {"done_by": "04:30", "max_minutes": 30,   # draft SLOs
               "max_failed_items": 5, "success_rate": 0.95},
       "runbook": "docs/runbook-example.md#rotate-covers"}
    ]}

Commands::

    python3 -I opskit/health.py page --out DIR     # HTML for the app's 运行看板 tab, prints the path
    python3 -I opskit/health.py report [--days 7]  # weekly Markdown report to stdout
    python3 -I opskit/health.py check              # exit 1 if anything needs attention (for cron alerts)
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from opskit import ledger  # noqa: E402
from opskit.common import ago, esc, fmt_dur, now, page, parse_ts, path, write_atomic  # noqa: E402


def load_tasks() -> list[dict]:
    f = path("tasks.json")
    if not os.path.exists(f):
        return []
    with open(f, encoding="utf-8") as fh:
        return json.load(fh).get("tasks", [])


def launchctl_status() -> dict:
    """label -> (pid or None, last exit code). Read-only; empty dict off macOS."""
    try:
        out = subprocess.run(["launchctl", "list"], capture_output=True, text=True, timeout=5).stdout
    except Exception:  # noqa: BLE001
        return {}
    st = {}
    for line in out.splitlines()[1:]:
        parts = line.split("\t")
        if len(parts) == 3:
            pid, code, label = parts
            st[label] = (None if pid == "-" else pid, code)
    return st


KIT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def runbook_url(ref: str) -> str:
    """tasks.json may say "docs/runbook.md#x" (relative to this repo), an absolute path, or a URL."""
    if "://" in ref:
        return ref
    p, _, frag = ref.partition("#")
    p = p if os.path.isabs(os.path.expanduser(p)) else os.path.join(KIT, p)
    return "file://" + os.path.expanduser(p) + (f"#{frag}" if frag else "")


def failed_items(r: dict) -> int:
    return int(sum(v for v in (r.get("errors") or {}).values() if isinstance(v, (int, float))))


def _hm(s: str) -> dt.time:
    h, m = s.split(":")
    return dt.time(int(h), int(m))


def judge_run(t: dict, r: dict) -> list[str]:
    """Which draft SLOs did this one run miss? Empty list = all good."""
    slo = t.get("slo") or {}
    miss = []
    if r.get("status") == "fail":
        miss.append("运行失败")
    end, start = parse_ts(r.get("ended")), parse_ts(r.get("started"))
    if slo.get("done_by") and end and start:
        limit = dt.datetime.combine(start.date(), _hm(slo["done_by"]), tzinfo=start.tzinfo)
        if limit < start:  # deadline is after midnight
            limit += dt.timedelta(days=1)
        if end > limit:
            miss.append(f"晚于 {slo['done_by']} 跑完")
    if slo.get("max_minutes") and r.get("duration_s") and r["duration_s"] > slo["max_minutes"] * 60:
        miss.append(f"超过 {slo['max_minutes']} 分钟")
    if slo.get("max_failed_items") is not None and failed_items(r) > slo["max_failed_items"]:
        miss.append(f"失败项 {failed_items(r)} > {slo['max_failed_items']}")
    totals = [v for k, v in (r.get("counts") or {}).items() if k.endswith("_total")]
    if slo.get("min_items") and totals:
        total = sum(totals)
        if total < slo["min_items"]:
            miss.append(f"处理量 {total} 少于 {slo['min_items']}（可能没读到数据）")
    return miss


def summarize(days: int = 14) -> dict:
    ref = now()
    since = ref - dt.timedelta(days=days)
    tasks = load_tasks()
    known = {t["id"] for t in tasks}
    all_runs = ledger.runs()
    for r in all_runs:  # tasks that log but aren't declared still show up
        if r["task"] not in known:
            tasks.append({"id": r["task"], "name": r["task"], "runner": "?"})
            known.add(r["task"])
    lstat = launchctl_status()
    out, attention = [], []
    for t in tasks:
        rs = [r for r in all_runs if r["task"] == t["id"] and (parse_ts(r.get("started")) or ref) >= since]
        rs.sort(key=lambda r: r.get("started") or "")
        last = rs[-1] if rs else None
        judged = [(r, judge_run(t, r)) for r in rs if not r.get("dry_run")]
        met = sum(1 for _, m in judged if not m)
        ok = sum(1 for r, _ in judged if r["status"] == "ok")
        durs = [r["duration_s"] for r, _ in judged if r.get("duration_s")]
        row = {
            "id": t["id"], "name": t.get("name", t["id"]), "runner": t.get("runner", "?"),
            "at": t.get("at", ""), "runbook": t.get("runbook", ""),
            "runs": len(judged), "ok": ok, "slo_met": met,
            "avg_s": sum(durs) / len(durs) if durs else None,
            "last": last, "last_miss": judge_run(t, last) if last else [],
            "spark": [{"d": r.get("duration_s") or 0, "f": bool(m)} for r, m in judged[-21:]],
        }
        if t.get("label") and lstat:
            st = lstat.get(t["label"])
            row["launchd"] = "未加载" if st is None else f"已加载，上次退出码 {st[1]}"
            if st is None:
                attention.append({"level": "crit", "task": row["name"], "what": "launchd 里找不到这个任务（没加载）"})
        # attention: failed last run / missed / SLO miss
        every = t.get("every_h")
        if last is None and every:
            attention.append({"level": "warn", "task": row["name"], "what": f"{days} 天内没有任何运行记录"})
        elif last is not None:
            lt = parse_ts(last.get("started"))
            if every and lt and (ref - lt).total_seconds() > every * 3600 * 1.5:
                attention.append({"level": "crit", "task": row["name"], "what": f"漏跑：上次是 {ago(lt, ref)}"})
            if last["status"] == "fail":
                attention.append({"level": "crit", "task": row["name"], "what": "上次运行失败：" + (", ".join(last.get("errors") or {}) or "没写错误类型")})
            elif row["last_miss"]:
                attention.append({"level": "warn", "task": row["name"], "what": "上次没达标：" + "；".join(row["last_miss"])})
        out.append(row)
    return {"generated": ref.isoformat(), "days": days, "tasks": out, "attention": attention}


def _spark(points) -> str:
    if not points:
        return "<span class=mute>—</span>"
    top = max(p["d"] for p in points) or 1
    bars = "".join(
        f"<i class='{'f' if p['f'] else ''}' style='height:{max(3, int(26 * p['d'] / top))}px' title='{fmt_dur(p['d'])}'></i>"
        for p in points)
    return f"<div class=spark>{bars}</div>"


def render_page(out_dir: str, days: int = 14) -> str:
    S = summarize(days)
    ref = parse_ts(S["generated"])
    lastnight = [t for t in S["tasks"] if t["last"] and (ref - parse_ts(t["last"]["started"])).total_seconds() < 86400]
    total_runs = sum(t["runs"] for t in S["tasks"])
    met = sum(t["slo_met"] for t in S["tasks"])
    crit = [a for a in S["attention"] if a["level"] == "crit"]

    k = "".join(f"<div class='card kpi'><b>{v}</b><span>{lab}</span></div>" for v, lab in [
        (len(S["tasks"]), "常驻任务"),
        (f"{met}/{total_runs}" if total_runs else "—", f"近 {days} 天达标次数（草拟 SLO）"),
        (len(crit), "要马上看的"),
        (len(lastnight), "过去 24 小时跑过的任务"),
    ])
    if S["attention"]:
        att = "".join(f"<tr><td><span class='pill {a['level']}'>{'要处理' if a['level']=='crit' else '留意'}</span></td>"
                      f"<td>{esc(a['task'])}</td><td>{esc(a['what'])}</td></tr>" for a in S["attention"])
        att = f"<table><tr><th>级别</th><th>任务</th><th>情况</th></tr>{att}</table>"
    else:
        att = "<p class=ok>✓ 全部正常：没有失败、漏跑或没达标的任务。</p>"

    def night_row(t):
        r = t["last"]
        cls = "crit" if r["status"] == "fail" else ("warn" if t["last_miss"] else "ok")
        word = {"crit": "失败", "warn": "没达标", "ok": "正常"}[cls]
        cnt = " · ".join(f"{k} {v}" for k, v in list((r.get("counts") or {}).items())[:4]) or "—"
        return (f"<tr><td>{esc(t['name'])}</td><td><span class='pill {cls}'>{word}</span></td>"
                f"<td>{esc((r.get('started') or '')[11:16])}</td><td>{fmt_dur(r.get('duration_s'))}</td>"
                f"<td class=mute>{esc(cnt)}</td></tr>")
    night = "".join(night_row(t) for t in lastnight) or "<tr><td colspan=5 class=mute>过去 24 小时没有运行记录</td></tr>"

    def task_row(t):
        rate = f"{t['ok']}/{t['runs']}" if t["runs"] else "—"
        rb = f"<a href='{esc(runbook_url(t['runbook']))}'>runbook</a>" if t["runbook"] else ""
        ld = f"<div class=mute>{esc(t['launchd'])}</div>" if t.get("launchd") else ""
        return (f"<tr><td><b>{esc(t['name'])}</b><div class=mute>{esc(t['id'])} · {esc(t['runner'])} · {esc(t['at'])}</div>{ld}</td>"
                f"<td>{rate}</td><td>{t['slo_met']}/{t['runs'] or '—'}</td><td>{fmt_dur(t['avg_s'])}</td>"
                f"<td>{_spark(t['spark'])}</td><td>{ago(parse_ts(t['last']['started']) if t['last'] else None, ref)}</td><td>{rb}</td></tr>")
    rows = "".join(task_row(t) for t in S["tasks"])

    body = f"""
<h1>运行看板</h1><div class=sub>只读 runs.jsonl 和 tasks.json · 生成于 {esc(S['generated'][:16].replace('T',' '))} · 近 {days} 天</div>
<div class=grid style='margin-top:12px'>{k}</div>
<h2>值得你看的</h2><div class=card>{att}</div>
<h2>昨夜（过去 24 小时）</h2><div class=card><table><tr><th>任务</th><th>结果</th><th>开始</th><th>耗时</th><th>计数</th></tr>{night}</table></div>
<h2>全部常驻任务</h2><div class=card><table><tr><th>任务</th><th>成功</th><th>达标</th><th>平均耗时</th><th>最近 21 次耗时（红=没达标）</th><th>上次</th><th></th></tr>{rows}</table></div>
<p class=sub>SLO 是草拟的目标，写在 tasks.json 里。攒够一周以上的记录再定正式值。</p>"""
    os.makedirs(out_dir, exist_ok=True)
    f = os.path.join(out_dir, "health.html")
    write_atomic(f, page("运行看板", body, {"attention": S["attention"]}))
    return f


def render_md(days: int = 7) -> str:
    S = summarize(days)
    lines = [f"# 运行周报（近 {days} 天，生成于 {S['generated'][:16].replace('T', ' ')}）", "",
             "| 任务 | 运行 | 成功 | 达标 | 平均耗时 | 上次 |", "|---|---|---|---|---|---|"]
    for t in S["tasks"]:
        last = t["last"]["status"] if t["last"] else "—"
        lines.append(f"| {t['name']} | {t['runs']} | {t['ok']} | {t['slo_met']} | {fmt_dur(t['avg_s'])} | {last} |")
    lines += ["", "## 要看的", ""]
    lines += [f"- [{a['level']}] {a['task']}：{a['what']}" for a in S["attention"]] or ["- 无"]
    return "\n".join(lines) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Health board for unattended jobs.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("page"); p.add_argument("--out", default=path("cache", "x")[:-2]); p.add_argument("--days", type=int, default=14)
    r = sub.add_parser("report"); r.add_argument("--days", type=int, default=7)
    sub.add_parser("check")
    a = ap.parse_args(argv)
    if a.cmd == "page":
        print(render_page(a.out, a.days))
    elif a.cmd == "report":
        sys.stdout.write(render_md(a.days))
    else:
        att = summarize(2)["attention"]
        for x in att:
            print(f"[{x['level']}] {x['task']}: {x['what']}")
        return 1 if any(x["level"] == "crit" for x in att) else 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
