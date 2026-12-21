#!/usr/bin/env python3
"""Daily plan: a checklist the human ticks in the app, and that any agent can
also tick, cross out or reschedule from the terminal, with its name on it.

Data in $OPSKIT_HOME/plan/<YYYY-MM-DD>/:
    plan.json   the day's plan (written by whatever makes your morning plan)
    ticks.json  {item_id: {"mark": "done|cross|defer|notdo", "by": "...", "t": ..., "reason": ...}}
    log.md      one line per change: when, who, what, why (read back the next morning)

plan.json::

    {"date": "2026-01-15", "title": "周四",
     "sections": [{"name": "必须做", "items": [{"id": "pr-review", "text": "回 PR 评论", "must": true}]},
                  {"name": "有空就做", "items": [...]}],
     "order": [{"when": "上午", "what": "回 PR 评论", "dur": "约 30 分钟"}]}

Agents (``--by`` is required and may not be "user")::

    plan.py show
    plan.py tick pr-review --by codex
    plan.py cross pr-review --by claude-blog --reason "用户说今天不做了"
    plan.py defer pr-review --by gemini --reason "..." [--to 2026-01-16]
    plan.py clear pr-review --by codex             # only removes marks an agent made
    plan.py order-set 2 --by codex --reason "..." --when 晚上
    plan.py order-add --by codex --reason "..." --when 睡前 --what "读论文" --dur "约 30 分钟" [--after 3]
    plan.py order-move 4 --to-row 1 --by codex --reason "..."
    plan.py add --section 有空就做 --id new-id --text "..." --by codex --reason "..."

The human ticks in the page (served by ``plan.py serve``, 127.0.0.1:8790). A mark the human made
is never changed by an agent: the tool refuses.
"""
from __future__ import annotations

import argparse
import fcntl
import json
import os
import sys
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from opskit.common import clean_text, esc, iso, now, page, path, write_atomic  # noqa: E402

MARKS = {"done": "✓ 做完", "cross": "✕ 没做成", "defer": "→ 挪走", "notdo": "— 今天不做"}


def day_dir(date: str) -> str:
    return os.path.dirname(path("plan", date, "x"))


def latest_date() -> str | None:
    root = os.path.dirname(path("plan", "x"))
    days = sorted(d for d in os.listdir(root) if os.path.exists(os.path.join(root, d, "plan.json"))) if os.path.isdir(root) else []
    return days[-1] if days else None


def load(date: str) -> tuple[dict, dict]:
    d = day_dir(date)
    with open(os.path.join(d, "plan.json"), encoding="utf-8") as f:
        plan = json.load(f)
    tf = os.path.join(d, "ticks.json")
    ticks = {}
    if os.path.exists(tf):
        with open(tf, encoding="utf-8") as fh:
            ticks = json.load(fh)
    return plan, ticks


@contextmanager
def locked(date: str):
    """Read-latest, change one thing, write back, under a file lock, so the page
    and several agents never overwrite each other's ticks."""
    lf = os.path.join(day_dir(date), ".lock")
    with open(lf, "w") as fh:
        fcntl.flock(fh, fcntl.LOCK_EX)
        plan, ticks = load(date)
        box = {"plan": plan, "ticks": ticks}
        yield box
        write_atomic(os.path.join(day_dir(date), "ticks.json"), json.dumps(box["ticks"], ensure_ascii=False, indent=1))
        write_atomic(os.path.join(day_dir(date), "plan.json"), json.dumps(box["plan"], ensure_ascii=False, indent=1))
        fcntl.flock(fh, fcntl.LOCK_UN)


def audit(date: str, who: str, what: str, reason: str = "") -> None:
    line = f"- {now().strftime('%H:%M')} **{who}** {what}" + (f"（原因：{reason}）" if reason else "") + "\n"
    with open(os.path.join(day_dir(date), "log.md"), "a", encoding="utf-8") as f:
        f.write(line)


def all_items(plan: dict) -> dict:
    return {it["id"]: it for s in plan.get("sections", []) for it in s.get("items", [])}


class Refused(Exception):
    pass


def set_mark(date: str, item: str, mark: str | None, by: str, reason: str = "", to: str | None = None) -> str:
    with locked(date) as box:
        items = all_items(box["plan"])
        if item not in items:
            raise Refused(f"不认识的 id {item!r}；先跑 show")
        cur = box["ticks"].get(item)
        if by != "user" and cur and cur.get("by") == "user":
            if mark == "done" and cur.get("mark") == "done":
                return "用户已经勾过了，保留用户的勾"
            raise Refused("这一项是用户自己标的，Agent 不能改")
        if mark is None:
            box["ticks"].pop(item, None)
        else:
            box["ticks"][item] = {"mark": mark, "by": by, "t": iso(now()), "reason": clean_text(reason) or None, "to": to}
    word = "去掉标记" if mark is None else MARKS[mark] + (f"（到 {to}）" if to else "")
    audit(date, by, f"{word}：{items[item]['text']}", reason)
    return f"已{word}：{items[item]['text']}"


def edit_order(date: str, by: str, reason: str, op: str, row: int | None = None, **kw) -> str:
    with locked(date) as box:
        order = box["plan"].setdefault("order", [])
        if op == "add":
            new = {k: clean_text(v, 80) for k, v in kw.items() if k in ("when", "what", "dur") and v}
            pos = len(order) if kw.get("after") is None else int(kw["after"])
            order.insert(pos, new)
            msg = f"顺序第 {pos + 1} 行加了「{new.get('what', '')}」"
        else:
            if not row or not 1 <= row <= len(order):
                raise Refused(f"没有第 {row} 行（共 {len(order)} 行）")
            if op == "set":
                for k in ("when", "what", "dur"):
                    if kw.get(k):
                        order[row - 1][k] = clean_text(kw[k], 80)
                msg = f"改了顺序第 {row} 行"
            else:  # move
                to = int(kw["to_row"])
                order.insert(to - 1, order.pop(row - 1))
                msg = f"顺序第 {row} 行挪到第 {to} 行"
    audit(date, by, msg, reason)
    return msg


def add_item(date: str, by: str, reason: str, section: str, item_id: str, text: str, must: bool = False) -> str:
    with locked(date) as box:
        if item_id in all_items(box["plan"]):
            raise Refused(f"id {item_id!r} 已经有了")
        secs = box["plan"].setdefault("sections", [])
        sec = next((s for s in secs if s["name"] == section), None)
        if sec is None:
            sec = {"name": section, "items": []}
            secs.append(sec)
        sec["items"].append({"id": item_id, "text": clean_text(text, 120), "must": must, "added_by": by})
    audit(date, by, f"加了一项：{text}", reason)
    return f"已加：{text}"


# ---------- page ----------

PLAN_CSS = """.item{display:flex;gap:10px;align-items:flex-start;padding:8px 4px;border-bottom:1px solid var(--line)}
.item:last-child{border:0}.box{width:20px;height:20px;border:1.5px solid var(--mute);border-radius:6px;flex:none;cursor:pointer;display:grid;place-items:center;font-size:13px}
.item.done .box{background:var(--ok);border-color:var(--ok);color:#fff}.item.done .t{text-decoration:line-through;color:var(--mute)}
.item.cross .t,.item.defer .t,.item.notdo .t{color:var(--mute)}.who{font-size:11.5px;color:var(--mute)}.must{color:var(--crit);font-size:11px;margin-left:6px}
.ro .box{cursor:default}"""

PLAN_JS = """const D=JSON.parse(document.getElementById('data').textContent);const live=location.protocol.startsWith('http');
if(!live)document.body.classList.add('ro');
function apply(t){document.querySelectorAll('.item').forEach(el=>{const m=t[el.dataset.id];el.className='item'+(m?' '+m.mark:'');
 el.querySelector('.box').textContent=m?{done:'✓',cross:'✕',defer:'→',notdo:'—'}[m.mark]:'';
 el.querySelector('.who').textContent=m?((m.by==='user'?'你':m.by)+(m.reason?'：'+m.reason:'')):'';});
 const n=Object.values(t).filter(x=>x.mark==='done').length;document.getElementById('cnt').textContent=n+' / '+D.total;}
apply(D.ticks);
if(live){document.querySelectorAll('.box').forEach(b=>b.onclick=()=>{const id=b.parentNode.dataset.id;
 fetch('/api/tick',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({date:D.date,id:id})})
 .then(r=>r.json()).then(j=>{if(j.ticks)apply(j.ticks);else alert(j.error)});});
 setInterval(()=>fetch('/api/ticks?date='+D.date).then(r=>r.json()).then(j=>apply(j.ticks)),5000);}"""


def render_html(date: str) -> str:
    plan, ticks = load(date)
    secs = []
    for s in plan.get("sections", []):
        its = "".join(
            f"<div class=item data-id='{esc(i['id'])}'><div class=box></div><div><span class=t>{esc(i['text'])}</span>"
            f"{'<span class=must>必须</span>' if i.get('must') else ''}<div class=who></div></div></div>" for i in s.get("items", []))
        secs.append(f"<h2>{esc(s['name'])}</h2><div class=card>{its}</div>")
    order = "".join(f"<tr><td>{n}</td><td>{esc(o.get('when', ''))}</td><td>{esc(o.get('what', ''))}</td><td class=mute>{esc(o.get('dur', ''))}</td></tr>"
                    for n, o in enumerate(plan.get("order", []), 1))
    logf = os.path.join(day_dir(date), "log.md")
    log = []
    if os.path.exists(logf):
        with open(logf, encoding="utf-8") as fh:
            log = fh.read().strip().splitlines()[-8:]
    logh = "".join(f"<li>{esc(x.lstrip('- ').replace('**', ''))}</li>" for x in log) or "<li class=mute>还没有</li>"
    body = (f"<h1>今日安排 · {esc(plan.get('title', date))}</h1><div class=sub>{esc(date)} · 做完 <b id=cnt></b> · "
            f"点方框打勾；Agent 用 plan.py 勾的会写上它的名字</div>"
            + "".join(secs)
            + f"<h2>大概顺序</h2><div class=card><table><tr><th>#</th><th>时段</th><th>做什么</th><th>多久</th></tr>{order}</table></div>"
            + f"<h2>今天的改动记录</h2><div class=card><ul>{logh}</ul></div>")
    data = {"date": date, "ticks": ticks, "total": len(all_items(plan))}
    return page("今日安排", body, data, PLAN_CSS, PLAN_JS)


def render_page(out_dir: str, date: str | None = None) -> str:
    date = date or latest_date()
    os.makedirs(out_dir, exist_ok=True)
    f = os.path.join(out_dir, "plan.html")
    write_atomic(f, render_html(date) if date else page("今日安排", "<h1>今日安排</h1><p class=mute>还没有安排。</p>"))
    return f


class Handler(BaseHTTPRequestHandler):
    def _json(self, obj, code=200):
        b = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def do_GET(self):  # noqa: N802
        u = urlparse(self.path)
        if u.path == "/api/ticks":
            date = parse_qs(u.query).get("date", [latest_date()])[0]
            try:
                return self._json({"ticks": load(date)[1]})
            except FileNotFoundError:
                return self._json({"ticks": {}})
        date = latest_date()
        b = (render_html(date) if date else page("今日安排", "<p class=mute>还没有安排。</p>")).encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        self.wfile.write(b)

    def do_POST(self):  # noqa: N802
        if urlparse(self.path).path != "/api/tick":
            return self._json({"error": "not found"}, 404)
        req = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0)) or 0) or b"{}")
        date, item = req.get("date"), req.get("id")
        try:
            cur = load(date)[1].get(item)
            set_mark(date, item, None if cur and cur.get("mark") == "done" else "done", "user")
            return self._json({"ticks": load(date)[1]})
        except (Refused, FileNotFoundError) as e:
            return self._json({"error": str(e)}, 400)

    def log_message(self, *a):
        pass


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Daily plan that people and agents both tick.")
    ap.add_argument("--date", help="default: the latest day that has a plan")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("show")
    for name in ("tick", "cross", "defer", "notdo", "clear"):
        s = sub.add_parser(name); s.add_argument("item"); s.add_argument("--by", required=True); s.add_argument("--reason", default="")
        if name == "defer":
            s.add_argument("--to")
    os_ = sub.add_parser("order-set"); os_.add_argument("row", type=int)
    oa = sub.add_parser("order-add"); oa.add_argument("--after", type=int)
    om = sub.add_parser("order-move"); om.add_argument("row", type=int); om.add_argument("--to-row", type=int, required=True)
    for s in (os_, oa):
        s.add_argument("--when"); s.add_argument("--what"); s.add_argument("--dur")
    ad = sub.add_parser("add"); ad.add_argument("--section", required=True); ad.add_argument("--id", required=True)
    ad.add_argument("--text", required=True); ad.add_argument("--must", action="store_true")
    for s in (os_, oa, om, ad):
        s.add_argument("--by", required=True); s.add_argument("--reason", required=True)
    pg = sub.add_parser("page"); pg.add_argument("--out", required=True)
    sv = sub.add_parser("serve"); sv.add_argument("--port", type=int, default=8790)
    sv.add_argument("--exit-with-parent", action="store_true", help="stop when the process that started us is gone")
    a = ap.parse_args(argv)

    if a.cmd == "serve":
        srv = ThreadingHTTPServer(("127.0.0.1", a.port), Handler)  # localhost only
        print(f"http://127.0.0.1:{a.port}/", flush=True)
        if a.exit_with_parent:  # the app may be killed without a chance to stop us
            import threading, time
            parent = os.getppid()
            def watch():
                while os.getppid() == parent:
                    time.sleep(2)
                srv.shutdown()
            threading.Thread(target=watch, daemon=True).start()
        srv.serve_forever()
        return 0
    if a.cmd == "page":
        print(render_page(a.out, a.date))
        return 0
    date = a.date or latest_date()
    if not date:
        print("还没有任何一天的安排（plan/<日期>/plan.json）")
        return 1
    if a.cmd == "show":
        plan, ticks = load(date)
        print(f"{date} {plan.get('title', '')}")
        for s in plan.get("sections", []):
            print(f"[{s['name']}]")
            for i in s.get("items", []):
                m = ticks.get(i["id"])
                tag = f"{MARKS[m['mark']]}（{'你' if m['by'] == 'user' else m['by']}）" if m else "  ·"
                print(f"  {i['id']:<18} {tag:<14} {i['text']}")
        print("[大概顺序]")
        for n, o in enumerate(plan.get("order", []), 1):
            print(f"  {n}. {o.get('when', '')}  {o.get('what', '')}  {o.get('dur', '')}")
        return 0
    if getattr(a, "by", "") == "user":
        print("--by 要写 Agent 的名字（codex、gemini、claude-某对话）；user 只留给页面上人手打的勾")
        return 2
    try:
        if a.cmd in ("tick", "cross", "defer", "notdo", "clear"):
            if a.cmd in ("cross", "defer", "notdo") and not a.reason:
                raise Refused(f"{a.cmd} 要写 --reason，最好用用户的原话")
            mark = {"tick": "done", "clear": None}.get(a.cmd, a.cmd)
            print(set_mark(date, a.item, mark, a.by, a.reason, getattr(a, "to", None)))
        elif a.cmd.startswith("order-"):
            op = a.cmd.split("-")[1]
            print(edit_order(date, a.by, a.reason, op, getattr(a, "row", None), when=getattr(a, "when", None),
                             what=getattr(a, "what", None), dur=getattr(a, "dur", None),
                             after=getattr(a, "after", None), to_row=getattr(a, "to_row", None)))
        elif a.cmd == "add":
            print(add_item(date, a.by, a.reason, a.section, a.id, a.text, a.must))
    except Refused as e:
        print(f"没改：{e}")
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
