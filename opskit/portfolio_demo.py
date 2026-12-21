#!/usr/bin/env python3
"""股票 tab — a DEMO of plugging any local script into the app.

This is not a trading tool. It reads a made-up holdings file and makes up
prices, so the page has something to show. The point is the contract every
tab follows:

    1. the app runs ``<python> -I <script> page --out <cache dir>`` (30 s timeout)
    2. the script writes one HTML file and prints its path as the last line
    3. exit code 0 = show it, anything else = show the output as an error

To plug in your own data source (a broker's local API, a CSV export, ...),
replace ``load_quotes()``. Keep it read-only.

$OPSKIT_HOME/portfolio/holdings.csv::

    symbol,name,qty,cost,currency
    DEMO1,示例科技,120,10.50,USD
"""
from __future__ import annotations

import argparse
import csv
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from opskit.common import esc, now, page, path, write_atomic  # noqa: E402

FX = {"USD": 1.0, "CAD": 1.37, "CNY": 7.20}  # made-up fixed rates for the demo


def load_holdings() -> list[dict]:
    f = path("portfolio", "holdings.csv")
    if not os.path.exists(f):
        return []
    with open(f, encoding="utf-8") as fh:
        return [dict(r, qty=float(r["qty"]), cost=float(r["cost"])) for r in csv.DictReader(fh)]


def load_quotes(holdings: list[dict]) -> dict:
    """Fake prices that drift slowly with the clock, so a refresh changes the page."""
    t = now().timestamp() / 600
    out = {}
    for i, h in enumerate(holdings):
        out[h["symbol"]] = round(h["cost"] * (1 + 0.12 * math.sin(t / 7 + i * 1.7) + 0.03 * i), 2)
    return out


def render_page(out_dir: str) -> str:
    H = load_holdings()
    Q = load_quotes(H)
    rows, total, total_cost = [], 0.0, 0.0
    for h in H:
        px = Q[h["symbol"]]
        mv = px * h["qty"] / FX[h.get("currency", "USD")]
        cv = h["cost"] * h["qty"] / FX[h.get("currency", "USD")]
        total += mv
        total_cost += cv
        pnl = mv - cv
        rows.append(f"<tr><td><b>{esc(h['symbol'])}</b><div class=mute>{esc(h['name'])}</div></td><td>{h['qty']:g}</td>"
                    f"<td>{px:,.2f}</td><td data-usd='{mv:.2f}'></td><td class={'ok' if pnl >= 0 else 'crit'} data-usd='{pnl:.2f}'></td></tr>")
    body = f"""<h1>股票（演示）</h1>
<div class=sub>⚠ 演示数据：持仓和价格都是编的，不是任何真实账户，也不是投资建议 · 生成于 {now().strftime('%H:%M:%S')}</div>
<div class=grid style='margin-top:12px'><div class='card kpi'><b data-usd='{total:.2f}'></b><span>总市值</span></div>
<div class='card kpi'><b class={'ok' if total >= total_cost else 'crit'} data-usd='{total - total_cost:.2f}'></b><span>浮动盈亏</span></div>
<div class='card kpi'><b><select id=cur><option>USD</option><option>CAD</option><option>CNY</option></select></b><span>显示币种（记在网址 #cur= 里）</span></div></div>
<h2>持仓</h2><div class=card><table><tr><th>代码</th><th>数量</th><th>现价</th><th>市值</th><th>盈亏</th></tr>{''.join(rows)}</table></div>
<p class=sub>想接自己的数据：改 opskit/portfolio_demo.py 里的 load_quotes()，只读，不下单。</p>"""
    js = """const FX=%s;const sel=document.getElementById('cur');const m=location.hash.match(/cur=(\\w+)/);if(m)sel.value=m[1];
function show(){const c=sel.value,r=FX[c];document.querySelectorAll('[data-usd]').forEach(e=>{e.textContent=(parseFloat(e.dataset.usd)*r).toLocaleString(undefined,{maximumFractionDigits:0})+' '+c});location.hash='cur='+c;}
sel.onchange=show;show();""" % FX
    os.makedirs(out_dir, exist_ok=True)
    f = os.path.join(out_dir, "portfolio.html")
    write_atomic(f, page("股票（演示）", body, {"demo": True}, "select{font:inherit;font-size:20px;border:0;background:none;color:inherit}", js))
    return f


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Demo tab: fake portfolio page.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("page"); p.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    print(render_page(a.out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
