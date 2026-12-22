#!/usr/bin/env python3
"""Progress board: every agent (Claude, Codex, Gemini, a side session) writes
"where is this project now" to one place; the 项目 tab draws it.

It only keeps records. It never schedules or starts an agent.

Data in $OPSKIT_HOME/progress/:
    projects.json   project definitions (name, goal, stages, deadline)
    events.jsonl    append-only: one line per stage change / note / question / answer

Commands (all print one line and exit 0, even when the write fails)::

    progress.py add --id blog --name "个人博客" --stage 设计 --stage 写代码 --stage 上线 [--deadline 2026-02-01]
    progress.py log --project blog --stage 写代码 --status doing|done|blocked|todo --note "..." [--agent codex] [--link PATH]
    progress.py note --project blog --note "..."
    progress.py ask --project blog --question "域名用哪个？"        # something only the human can decide
    progress.py resolve --project blog --id q1 --answer "用 .dev"
    progress.py list | show --project blog
    progress.py order --set blog,thesis,...                        # project order (the 排序 button saves this)
    progress.py page --out DIR                                     # HTML for the app, prints the path

Rules: one sentence per note (<=160 chars, longer is cut); never passwords,
tokens or private chat text; never edit old lines, write a correcting line.
"""
from __future__ import annotations

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from opskit.common import (ago, append_jsonl, clean_text, esc, iso, now, page, parse_ts,  # noqa: E402
                           path, read_jsonl, write_atomic)

STATUS = {"todo": "未开始", "doing": "进行中", "done": "完成", "blocked": "卡住"}


def _pfile():
    return path("progress", "projects.json")


def _efile():
    return path("progress", "events.jsonl")


def load_projects() -> dict:
    f = _pfile()
    if not os.path.exists(f):
        return {}
    with open(f, encoding="utf-8") as fh:
        return json.load(fh)


def save_projects(p: dict) -> None:
    write_atomic(_pfile(), json.dumps(p, ensure_ascii=False, indent=2) + "\n")


def event(kind: str, project: str, agent: str = "claude", **kw) -> None:
    row = {"t": iso(now()), "kind": kind, "project": project, "agent": clean_text(agent, 40)}
    row.update({k: (clean_text(v) if isinstance(v, str) else v) for k, v in kw.items() if v is not None})
    append_jsonl(_efile(), row)


def state(pid: str, projects: dict | None = None) -> dict:
    """Fold the event log into the current state of one project."""
    projects = projects if projects is not None else load_projects()
    p = projects[pid]
    stages = {s: {"name": s, "status": "todo", "note": "", "t": None} for s in p.get("stages", [])}
    order = list(p.get("stages", []))
    asks, notes, last = {}, [], None
    for e in read_jsonl(_efile()):
        if e.get("project") != pid:
            continue
        last = e
        if e["kind"] == "log":
            s = e.get("stage", "")
            if s not in stages:
                stages[s] = {"name": s}
                order.append(s)
            stages[s].update(status=e.get("status", "doing"), note=e.get("note", ""), t=e["t"], agent=e.get("agent"), link=e.get("link"))
        elif e["kind"] == "ask":
            asks[e["id"]] = {"id": e["id"], "q": e.get("question", ""), "t": e["t"], "open": True}
        elif e["kind"] == "resolve" and e.get("id") in asks:
            asks[e["id"]].update(open=False, answer=e.get("answer", ""))
        if e["kind"] in ("log", "note"):
            notes.append(e)
    st = [stages[s] for s in order]
    cur = next((s for s in st if s["status"] in ("doing", "blocked")), None) or next((s for s in st if s["status"] == "todo"), None)
    return {"id": pid, **p, "stages_state": st, "done": sum(s["status"] == "done" for s in st),
            "current": cur, "asks_open": [a for a in asks.values() if a["open"]],
            "asks_closed": [a for a in asks.values() if not a["open"]],
            "recent": notes[-12:][::-1], "last": last}


def set_order(ids: list) -> list:
    """Rewrite projects.json in the given order. Projects not named keep their order, after the named ones."""
    P = load_projects()
    ids = [i for i in dict.fromkeys(ids) if i in P]
    save_projects({**{i: P[i] for i in ids}, **{k: v for k, v in P.items() if k not in ids}})
    return ids


def _need(projects, pid):
    if pid not in projects:
        print(f"[progress] 不认识的项目 {pid!r}；先 list 看看，或用 add 登记", file=sys.stderr)
        raise SystemExit(0)


def render_page(out_dir: str) -> str:
    P = load_projects()
    ref = now()
    S = [state(pid, P) for pid in P]
    rows = []
    for s in S:
        cur = s["current"]["name"] if s["current"] else "全部完成"
        blocked = s["current"] and s["current"]["status"] == "blocked"
        asks = f"<span class='pill warn'>等你决定 {len(s['asks_open'])}</span>" if s["asks_open"] else ""
        pct = int(100 * s["done"] / max(1, len(s["stages_state"])))
        dl = s.get("deadline") or ""
        if dl:
            days = (parse_ts(dl + "T23:59") - ref).days
            dl = f"<span class='{'crit' if days < 3 else 'mute'}'>{days} 天后截止</span>"
        upd = ago(parse_ts(s["last"]["t"]), ref) + f" · {esc(s['last']['agent'])}" if s["last"] else "—"
        stuck = "<span class='pill crit'>卡住</span> " if blocked else ""
        rows.append(
            f"<tr class=row data-id='{esc(s['id'])}' tabindex=0><td><span class=grip aria-hidden=true>⋮⋮</span><b>{esc(s['name'])}</b><div class=mute>{esc(s['id'])}</div></td>"
            f"<td style='min-width:140px'><div class=bar><i style='width:{pct}%'></i></div><span class=mute>{s['done']}/{len(s['stages_state'])}</span></td>"
            f"<td>{stuck}{esc(cur)}</td><td>{asks}</td><td>{dl}</td><td class=mute>{upd}</td></tr>")
    overview = ("<table><tr><th>项目</th><th>阶段</th><th>现在</th><th></th><th>截止</th><th>最近更新</th></tr>"
                + "".join(rows) + "</table>") if rows else "<p class=mute>还没有项目。用 progress.py add 登记一个。</p>"

    details = []
    for s in S:
        tl = "".join(
            f"<tr><td><span class='pill {dict(done='ok', blocked='crit', doing='warn').get(x['status'], '')}'>{STATUS.get(x['status'], x['status'])}</span></td>"
            f"<td>{esc(x['name'])}</td><td>{esc(x.get('note', ''))}</td><td class=mute>{esc(x.get('agent') or '')}</td>"
            f"<td class=mute>{ago(parse_ts(x['t']), ref) if x.get('t') else ''}</td></tr>" for x in s["stages_state"])
        asks = "".join(f"<li><b>{esc(a['id'])}</b> {esc(a['q'])} <span class=mute>（{ago(parse_ts(a['t']), ref)}）</span></li>" for a in s["asks_open"]) or "<li class=mute>没有</li>"
        rec = "".join(f"<li><span class=mute>{ago(parse_ts(e['t']), ref)} · {esc(e['agent'])}</span> {esc(e.get('note', ''))}</li>" for e in s["recent"])
        details.append(f"""<section class=detail id='d-{esc(s['id'])}'>
<p><a href='#'>← 全部项目</a></p><h1>{esc(s['name'])}</h1><div class=sub>{esc(s.get('goal', ''))}</div>
<h2>阶段</h2><div class=card><table>{tl}</table></div>
<h2>等你决定</h2><div class=card><ul>{asks}</ul></div>
<h2>最近动态（谁做了什么）</h2><div class=card><ul>{rec or '<li class=mute>还没有</li>'}</ul></div></section>""")

    sort_btn = "<button id=sortbtn type=button title='点了以后上下拖动项目行'>↕ 排序</button>" if len(S) > 1 else ""
    body = (f"<section id=ov><div class=head><div><h1>项目</h1><div class=sub>所有 Agent 往同一个 events.jsonl 记进度 · "
            f"{len(S)} 个项目 · 等你决定 {sum(len(s['asks_open']) for s in S)} 件</div></div>{sort_btn}</div>"
            "<p class=hint>按住一行上下拖，或选中一行按 ↑ ↓；松手就保存。Esc 退出。</p>"
            f"<div class=card style='margin-top:12px'>{overview}</div></section>" + "".join(details))
    css = (".detail{display:none}tr.row{cursor:pointer}tr.row:hover{background:rgba(79,70,229,.06)}ul{margin:0;padding-left:18px}li{margin:4px 0}"
           ".head{display:flex;justify-content:space-between;align-items:flex-start;gap:12px}"
           "#sortbtn{font:inherit;font-size:13px;padding:5px 12px;border-radius:8px;border:1px solid rgba(127,127,127,.35);background:transparent;color:inherit;cursor:pointer}"
           "body.sorting #sortbtn{background:#4f46e5;border-color:#4f46e5;color:#fff}"
           ".hint,.grip{display:none}.hint{font-size:12.5px;opacity:.7;margin:6px 0 0}.grip{opacity:.5;margin-right:6px;letter-spacing:-2px}"
           "body.sorting .hint{display:block}body.sorting .grip{display:inline}body.sorting tr.row{cursor:grab;user-select:none}"
           "tr.row.drag{background:rgba(79,70,229,.14)}"
           "#toast{position:fixed;right:16px;bottom:14px;padding:6px 12px;border-radius:8px;font-size:12.5px;background:#4f46e5;color:#fff;display:none}")
    # Sorting: drag a row (or ↑ ↓ on a focused row). In OpsBoard.app the new order goes to the app through
    # window.webkit.messageHandlers.projOrder, and the app runs `progress.py order --set ...`.
    # Opened in a plain browser there is no such channel, so it only says so.
    js = """function route(){const m=location.hash.match(/p=([^&]+)/);document.getElementById('ov').style.display=m?'none':'block';
document.querySelectorAll('.detail').forEach(d=>d.style.display=(m&&d.id==='d-'+decodeURIComponent(m[1]))?'block':'none');}
addEventListener('hashchange',route);route();
let sorting=false,drag=null;const toast=document.createElement('div');toast.id='toast';document.body.appendChild(toast);
function say(m){toast.textContent=m;toast.style.display='block';clearTimeout(say.t);say.t=setTimeout(()=>toast.style.display='none',1800);}
function save(){const ids=[...document.querySelectorAll('#ov tr.row')].map(r=>r.dataset.id);
const b=window.webkit&&window.webkit.messageHandlers&&window.webkit.messageHandlers.projOrder;
if(b){b.postMessage(ids.join(','));say('顺序已保存');}else say('浏览器里打开时存不了顺序，请在 OpsBoard.app 里排');}
function toggle(){sorting=!sorting;document.body.classList.toggle('sorting',sorting);document.getElementById('sortbtn').textContent=sorting?'✓ 排好了':'↕ 排序';}
document.addEventListener('click',e=>{if(e.target.closest('#sortbtn')){toggle();return;}if(sorting)return;
const r=e.target.closest('tr.row');if(r&&!e.target.closest('a'))location.hash='p='+encodeURIComponent(r.dataset.id);});
document.addEventListener('mousedown',e=>{if(!sorting||e.button!==0)return;const r=e.target.closest('tr.row');if(!r)return;
e.preventDefault();drag={r,moved:false};r.classList.add('drag');});
document.addEventListener('mousemove',e=>{if(!drag)return;const el=document.elementFromPoint(e.clientX,e.clientY);const h=el&&el.closest('tr.row');
if(!h||h===drag.r||h.parentNode!==drag.r.parentNode)return;const b=h.getBoundingClientRect();
h.parentNode.insertBefore(drag.r,e.clientY>(b.top+b.bottom)/2?h.nextElementSibling:h);drag.moved=true;});
document.addEventListener('mouseup',()=>{if(!drag)return;drag.r.classList.remove('drag');const m=drag.moved;drag=null;if(m)save();});
document.addEventListener('keydown',e=>{const r=e.target.closest&&e.target.closest('tr.row');
if(sorting&&r&&(e.key==='ArrowUp'||e.key==='ArrowDown')){e.preventDefault();const n=e.key==='ArrowUp'?r.previousElementSibling:r.nextElementSibling;
if(n&&n.classList.contains('row')){r.parentNode.insertBefore(r,e.key==='ArrowUp'?n:n.nextElementSibling);r.focus();save();}return;}
if(!sorting&&r&&e.key==='Enter')location.hash='p='+encodeURIComponent(r.dataset.id);
if(e.key==='Escape'&&sorting)toggle();});"""
    data = {"projects": [{"id": s["id"], "asks_open": len(s["asks_open"]), "done": s["done"], "stages": len(s["stages_state"])} for s in S]}
    os.makedirs(out_dir, exist_ok=True)
    f = os.path.join(out_dir, "projects.html")
    write_atomic(f, page("项目", body, data, css, js))
    return f


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Progress board shared by all agents.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    a_ = sub.add_parser("add")
    a_.add_argument("--id", required=True); a_.add_argument("--name", required=True)
    a_.add_argument("--goal", default=""); a_.add_argument("--deadline"); a_.add_argument("--stage", action="append", default=[])
    for name in ("log", "note", "ask", "resolve"):
        s = sub.add_parser(name)
        s.add_argument("--project", required=True)
        s.add_argument("--agent", default="claude")
        if name == "log":
            s.add_argument("--stage", required=True)
            s.add_argument("--status", required=True, choices=list(STATUS))
            s.add_argument("--note", default="")
            s.add_argument("--link")
        if name == "note":
            s.add_argument("--note", required=True)
        if name == "ask":
            s.add_argument("--question", required=True)
        if name == "resolve":
            s.add_argument("--id", required=True); s.add_argument("--answer", required=True)
    sub.add_parser("list")
    sh = sub.add_parser("show"); sh.add_argument("--project", required=True)
    od = sub.add_parser("order"); od.add_argument("--set", required=True, help="comma-separated project ids, top to bottom")
    pg = sub.add_parser("page"); pg.add_argument("--out", required=True)
    a = ap.parse_args(argv)

    try:
        P = load_projects()
        if a.cmd == "add":
            P[a.id] = {"name": a.name, "goal": a.goal, "deadline": a.deadline, "stages": a.stage}
            save_projects(P)
            print(f"[progress] 登记了 {a.id}")
        elif a.cmd == "log":
            _need(P, a.project)
            event("log", a.project, a.agent, stage=a.stage, status=a.status, note=a.note, link=a.link)
            print(f"[progress] 记了：{a.project} · {a.stage} · {STATUS[a.status]}")
        elif a.cmd == "note":
            _need(P, a.project)
            event("note", a.project, a.agent, note=a.note)
            print(f"[progress] 记了一条备注：{a.project}")
        elif a.cmd == "ask":
            _need(P, a.project)
            n = 1 + sum(1 for e in read_jsonl(_efile()) if e.get("project") == a.project and e["kind"] == "ask")
            event("ask", a.project, a.agent, id=f"q{n}", question=a.question)
            print(f"[progress] 记下待决定 q{n}：{a.project}")
        elif a.cmd == "resolve":
            _need(P, a.project)
            event("resolve", a.project, a.agent, id=a.id, answer=a.answer)
            print(f"[progress] {a.project} {a.id} 已决定")
        elif a.cmd == "list":
            for pid in P:
                s = state(pid, P)
                cur = s["current"]["name"] if s["current"] else "全部完成"
                q = f" · 等你决定 {len(s['asks_open'])}" if s["asks_open"] else ""
                print(f"{pid:<14} {s['name']}  {s['done']}/{len(s['stages_state'])}  现在：{cur}{q}")
        elif a.cmd == "show":
            _need(P, a.project)
            s = state(a.project, P)
            print(f"{s['name']}（{s['id']}）  截止 {s.get('deadline') or '-'}\n目标：{s.get('goal', '')}")
            for x in s["stages_state"]:
                print(f"  [{STATUS.get(x['status'], x['status'])}] {x['name']}  {x.get('note', '')}")
            for q in s["asks_open"]:
                print(f"  ? {q['id']} {q['q']}")
        elif a.cmd == "order":
            ids = set_order([x.strip() for x in a.set.split(",") if x.strip()])
            print(f"[progress] 顺序已存：{len(ids)} 个项目")
        elif a.cmd == "page":
            print(render_page(a.out))
    except SystemExit:
        raise
    except Exception as exc:  # noqa: BLE001
        print(f"[progress] warning: not recorded ({type(exc).__name__}: {exc})", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
