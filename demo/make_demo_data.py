#!/usr/bin/env python3
"""Fill $OPSKIT_HOME with made-up data so every tab has something to show.

    OPSKIT_HOME=~/.ops-kit-demo python3 demo/make_demo_data.py

Everything here is invented: task names are generic, numbers come from a
seeded random generator, projects and plan items are examples. Re-running
wipes and rewrites the demo folder (it refuses to touch a folder that has no
``.demo`` marker, so it can't clobber your real data).
"""
from __future__ import annotations

import datetime as dt
import json
import os
import random
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from opskit import ledger, plan, progress  # noqa: E402
from opskit.common import home, now, write_atomic  # noqa: E402

TASKS = [
    {"id": "nightly-sort", "name": "网盘夜间归档", "runner": "Claude 定时任务", "at": "02:30", "every_h": 24,
     "slo": {"done_by": "04:00", "max_minutes": 60}, "runbook": "docs/runbook-example.md#nightly-sort"},
    {"id": "rotate-covers", "name": "每晚换封面", "runner": "launchd", "at": "03:40", "every_h": 24,
     "slo": {"done_by": "04:30", "max_minutes": 30, "max_failed_items": 5, "min_items": 1000},
     "runbook": "docs/runbook-example.md#rotate-covers"},
    {"id": "voice-keepalive", "name": "云端音色保活", "runner": "launchd", "at": "05:10", "every_h": 24,
     "slo": {"max_minutes": 2}, "runbook": "docs/runbook-example.md#voice-keepalive"},
    {"id": "upload-retry", "name": "上传失败补传", "runner": "Claude 定时任务", "at": "05:30", "every_h": 24,
     "slo": {"max_minutes": 10}, "runbook": "docs/runbook-example.md#upload-retry"},
    {"id": "player-keepopen", "name": "早上打开播放器", "runner": "launchd", "at": "06:30", "every_h": 24,
     "runbook": "docs/runbook-example.md#player-keepopen"},
    {"id": "music-guard", "name": "关掉闲置的音乐 App", "runner": "launchd", "at": "每 5 分钟",
     "runbook": "docs/runbook-example.md#music-guard"},
]


def at(day: dt.date, hm: str, tz) -> dt.datetime:
    h, m = map(int, hm.split(":"))
    return dt.datetime(day.year, day.month, day.day, h, m, tzinfo=tz)


def make_runs(rng: random.Random, ref: dt.datetime) -> None:
    tz = ref.tzinfo
    for back in range(14, 0, -1):
        day = (ref - dt.timedelta(days=back - 1)).date()
        if at(day, "02:30", tz) > ref:
            continue
        # nightly-sort: usually quick, a long dedupe night once
        s = at(day, "02:30", tz) + dt.timedelta(minutes=rng.randint(3, 14))
        mins = rng.uniform(9, 22) if back != 11 else 71
        ledger.log("nightly-sort", "ok", s, s + dt.timedelta(minutes=mins),
                   counts={"moved": rng.choice([0, 0, 0, 1, 2, 5]), "deduped": 0 if back != 11 else 168,
                           "empty_dirs_removed": rng.choice([0, 0, 3])}, trigger="scheduled")
        # rotate-covers: ~1,500 items, 0-3 failures, one empty night
        s = at(day, "03:40", tz) + dt.timedelta(seconds=rng.randint(2, 9))
        if back == 6:
            ledger.log("rotate-covers", "ok", s, s + dt.timedelta(minutes=6),
                       counts={"items_total": 0, "items_ok": 0, "libs_ok": 126}, trigger="launchd")
        else:
            fails = rng.choice([0, 0, 1, 1, 2, 3])
            ledger.log("rotate-covers", "ok", s, s + dt.timedelta(minutes=rng.uniform(20, 27)),
                       counts={"items_total": 1506 + back % 7, "items_ok": 1506 + back % 7 - fails, "libs_ok": 126},
                       errors={"item:no_usable_frame": fails} if fails else {}, trigger="launchd")
        # voice-keepalive: pings every 4th day
        s = at(day, "05:10", tz) + dt.timedelta(seconds=5)
        ping = back % 4 == 0
        ledger.log("voice-keepalive", "ok", s, s + dt.timedelta(seconds=2 if ping else 1),
                   counts={"voices": 1, "pinged": int(ping), "not_due": int(not ping)}, trigger="launchd")
        # upload-retry: the vendor keeps answering 403; one hang
        s = at(day, "05:30", tz) + dt.timedelta(minutes=rng.randint(0, 9))
        if back == 9:
            ledger.log("upload-retry", "fail", s, s + dt.timedelta(minutes=15), counts={"uploaded": 0, "pending": 48},
                       errors={"timeout_no_output": 1}, trigger="scheduled")
        elif back > 3:
            ledger.log("upload-retry", "fail", s, s + dt.timedelta(minutes=2), counts={"uploaded": 0, "pending": 48},
                       errors={"http_403": 48}, trigger="scheduled")
        # player-keepopen
        s = at(day, "06:30", tz) + dt.timedelta(seconds=4)
        ledger.log("player-keepopen", "ok", s, s + dt.timedelta(seconds=1),
                   counts={"opened": int(rng.random() < 0.7)}, trigger="launchd")
    # music-guard only logs when it acts
    for back in (12, 11, 10, 8):
        s = ref - dt.timedelta(days=back, hours=rng.randint(0, 5))
        ledger.log("music-guard", "ok", s, s + dt.timedelta(seconds=3), counts={"closed": 1}, trigger="launchd")


def make_progress(ref: dt.datetime) -> None:
    os.environ["OPSKIT_NOW"] = (ref - dt.timedelta(days=3)).isoformat()
    P = {
        "blog": {"name": "个人技术博客", "goal": "把三篇学习笔记整理成博客上线", "deadline": (ref + dt.timedelta(days=9)).date().isoformat(),
                 "stages": ["选框架", "迁移笔记", "配图", "上线"]},
        "paper-repro": {"name": "论文复现：检索增强小实验", "goal": "在小数据集上复现主表的两列", "deadline": (ref + dt.timedelta(days=2)).date().isoformat(),
                        "stages": ["读论文", "搭数据", "跑基线", "跑方法", "写对比"]},
        "job-kit": {"name": "求职材料", "goal": "简历、作品集链接、面试题卡片", "stages": ["简历初稿", "作品集", "模拟面试"]},
    }
    progress.save_projects(P)
    steps = [
        ("blog", "log", dict(stage="选框架", status="done", note="定了静态站点生成器"), "claude"),
        ("blog", "log", dict(stage="迁移笔记", status="doing", note="3 篇里迁了 2 篇"), "codex"),
        ("blog", "ask", dict(id="q1", question="域名用个人名字还是项目名？"), "claude"),
        ("paper-repro", "log", dict(stage="读论文", status="done", note="主表两列的设置记在 notes.md"), "gemini"),
        ("paper-repro", "log", dict(stage="搭数据", status="done", note="小数据集 2,000 条，切分固定种子"), "claude"),
        ("paper-repro", "log", dict(stage="跑基线", status="blocked", note="GPU 显存不够，batch 改小后重跑"), "claude"),
        ("paper-repro", "ask", dict(id="q1", question="基线用论文报告的数还是自己重跑的数？"), "claude"),
        ("job-kit", "log", dict(stage="简历初稿", status="done", note="一页纸，数字都核实过"), "claude"),
        ("job-kit", "log", dict(stage="作品集", status="doing", note="三个仓库的 README 在写"), "claude"),
    ]
    for i, (pid, kind, kw, agent) in enumerate(steps):
        os.environ["OPSKIT_NOW"] = (ref - dt.timedelta(hours=60 - i * 6)).isoformat()
        progress.event(kind, pid, agent, **kw)
    os.environ.pop("OPSKIT_NOW", None)


def make_plan(ref: dt.datetime) -> None:
    date = ref.date().isoformat()
    d = os.path.dirname(os.path.join(home(), "plan", date, "x"))
    os.makedirs(d, exist_ok=True)
    P = {"date": date, "title": "演示的一天",
         "sections": [
             {"name": "必须做", "items": [
                 {"id": "review-pr", "text": "回复开源 PR 的两条评论", "must": True},
                 {"id": "baseline", "text": "论文复现：batch 改小后重跑基线", "must": True}]},
             {"name": "有空就做", "items": [
                 {"id": "blog-post", "text": "博客：迁移第 3 篇笔记"},
                 {"id": "mock-interview", "text": "模拟面试：讲一次「出故障怎么办」"},
                 {"id": "cleanup", "text": "清理下载文件夹"}]}],
         "order": [{"when": "上午", "what": "回复 PR 评论", "dur": "约 30 分钟"},
                   {"when": "下午", "what": "重跑基线（后台跑，边跑边写博客）", "dur": "约 2 小时"},
                   {"when": "晚上", "what": "模拟面试", "dur": "约 40 分钟"}]}
    write_atomic(os.path.join(d, "plan.json"), json.dumps(P, ensure_ascii=False, indent=1))
    plan.set_mark(date, "review-pr", "done", "user")
    plan.set_mark(date, "blog-post", "done", "codex")
    plan.set_mark(date, "cleanup", "defer", "claude-demo", "用户说今天太累，挪到周末", to=(ref + dt.timedelta(days=2)).date().isoformat())


def make_portfolio() -> None:
    d = os.path.join(home(), "portfolio")
    os.makedirs(d, exist_ok=True)
    rows = ["symbol,name,qty,cost,currency", "DEMO1,示例科技,120,10.50,USD", "DEMO2,演示能源,300,4.20,USD",
            "DEMO3,样例消费,45,88.00,CAD", "DEMO4,虚构医药,800,12.30,CNY"]
    write_atomic(os.path.join(d, "holdings.csv"), "\n".join(rows) + "\n")


def main() -> int:
    root = home()
    if os.path.exists(root) and os.listdir(root) and not os.path.exists(os.path.join(root, ".demo")):
        print(f"{root} 里已经有数据而且不是演示文件夹，不动它。换一个 OPSKIT_HOME 再试。")
        return 1
    shutil.rmtree(root, ignore_errors=True)
    os.makedirs(root)
    open(os.path.join(root, ".demo"), "w").close()
    ref = now()
    write_atomic(os.path.join(root, "tasks.json"), json.dumps({"tasks": TASKS}, ensure_ascii=False, indent=1))
    make_runs(random.Random(42), ref)
    make_progress(ref)
    make_plan(ref)
    make_portfolio()
    print(f"演示数据写到了 {root}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
