"""HTML for the local screens. Server-rendered, no JavaScript, no external requests (fonts, scripts and images are never
loaded from anywhere). Every dynamic value goes through `esc`. Colour is never the only signal: severity is also written
as a word. Wording follows the rest of the tool: analysis only, nothing here is an order or a recommendation.
"""
from __future__ import annotations

import html

from ai_stock_scanner.backtest.monitor import TEXT as METHOD_TEXT
from ai_stock_scanner.holdings.monitor import ALARMS
from ai_stock_scanner.holdings.report import FLAG_TEXT, render_status
from ai_stock_scanner.plans.report import render_plan, size_brief

NAV = [("/board", "Board"), ("/", "Overview"), ("/holdings", "Holdings"), ("/plans", "Buy plans"), ("/backtest", "Kiểm nghiệm"), ("/inbox", "Inbox"), ("/journal", "Journal"), ("/system", "System")]

# One dark token layer for every page (spec v3 S12). Text colours reach 4.5:1 on --surface and --bg (tests/test_ui_theme.py).
# Vietnamese market colours: up green, down red, reference yellow, ceiling purple, floor cyan; colour is never the only signal.
TOKENS = {"bg": "#0B0E14", "surface": "#131722", "hover": "#1E222D", "line": "#2A2E39", "fg": "#E2E8F0", "mut": "#848E9C",
          "up": "#2EBD85", "down": "#F85A6A", "ref": "#F0B90B", "ceil": "#D47CFF", "floor": "#3CC8E6", "brand": "#2962FF",
          "link": "#7AA2FF", "sel": "#172033", "warn-bg": "#221D0C", "bad-bg": "#2A1419", "good-bg": "#0F241C"}
TEXT_TOKENS = ("fg", "mut", "up", "down", "ref", "ceil", "floor", "link")      # text colours ...
BACKGROUNDS = ("bg", "surface", "hover", "sel", "warn-bg", "bad-bg", "good-bg")  # ... on every background

CSS = ":root{" + ";".join(f"--{k}:{v}" for k, v in TOKENS.items()) + "}" + """
*{box-sizing:border-box}body{margin:0;font:14px/1.5 Inter,"Segoe UI",system-ui,sans-serif;color:var(--fg);background:var(--bg)}
header{background:var(--bg);border-bottom:1px solid var(--line);padding:.5rem 1.2rem;display:flex;gap:1.2rem;align-items:center;flex-wrap:wrap}
header b{font-size:1.02rem;letter-spacing:.02em}nav a{color:var(--mut);text-decoration:none;padding:.25rem .6rem;border-radius:4px}
nav a.on{background:var(--brand);color:#fff}nav a:hover:not(.on){background:var(--hover);color:var(--fg)}
main{max-width:1100px;margin:1rem auto;padding:0 1rem 3rem}
h1{font-size:1.25rem;margin:.2rem 0 .8rem}h2{font-size:1.02rem;margin:1.3rem 0 .5rem}h3{font-size:.95rem}
.card{background:var(--surface);border:1px solid var(--line);border-radius:6px;padding:.8rem 1rem;margin:.6rem 0}
.banner{border-left:4px solid var(--ref);background:var(--warn-bg)}.banner.bad{border-left-color:var(--down);background:var(--bad-bg)}
.banner.good{border-left-color:var(--up);background:var(--good-bg)}
table{border-collapse:collapse;width:100%;background:var(--surface)}th,td{border-bottom:1px solid var(--line);padding:.35rem .55rem;text-align:left;vertical-align:top}
th{background:var(--hover);font-weight:600;color:var(--mut)}td.n,.n{text-align:right;font-variant-numeric:tabular-nums}
tr:hover td{background:var(--hover)}
.tag{display:inline-block;padding:0 .45rem;border-radius:3px;font-size:.8rem;font-weight:600;border:1px solid currentColor}
.HIGH{color:var(--down)}.MEDIUM{color:var(--ref)}.INFO,.HOLD{color:var(--up)}.mut{color:var(--mut)}
.up{color:var(--up)}.dn{color:var(--down)}.ref{color:var(--ref)}.ce{color:var(--ceil)}.fl{color:var(--floor)}
.ok{color:var(--up);font-weight:600}.no{color:var(--down);font-weight:600}
code,pre{font-family:"Cascadia Mono",Consolas,monospace}
pre{white-space:pre-wrap;background:var(--bg);border:1px solid var(--line);border-radius:4px;padding:.6rem;margin:.4rem 0;font-size:13px;line-height:1.45}
form{margin:.4rem 0}.row{display:flex;gap:.7rem;flex-wrap:wrap;align-items:flex-end}.row label{display:flex;flex-direction:column;font-size:.82rem;color:var(--mut)}
input,select,textarea{font:inherit;padding:.3rem .4rem;border:1px solid var(--line);background:var(--bg);color:var(--fg);border-radius:4px;min-width:7rem}
textarea{width:100%;min-height:4rem}input:focus,select:focus,textarea:focus,button:focus-visible,a:focus-visible{outline:2px solid var(--brand);outline-offset:1px}
button{font:inherit;padding:.35rem .9rem;border:1px solid var(--brand);background:var(--brand);color:#fff;border-radius:4px;cursor:pointer}
button.sec{background:transparent;color:var(--link)}button[aria-pressed=true]{background:var(--brand);color:#fff}
a{color:var(--link)}details summary{cursor:pointer}small,.small{font-size:.85rem}
footer{color:var(--mut);font-size:.85rem;margin-top:2rem}
"""


def esc(x) -> str:
    return html.escape("" if x is None else str(x), quote=True)


def money(v) -> str:
    return "n/a" if v is None else f"{v:,.0f}"


def layout(title: str, active: str, body: str, *, msg: str | None = None, level: str = "ok", lang: str = "en",
           extra_css: str = "", main_class: str = "", scripts: tuple[str, ...] = (), refresh_s: int | None = None) -> str:
    """`scripts` are local /static/ paths (only the board has any; its CSP allows 'self' scripts and nothing else).
    `refresh_s`: reload the page after this many seconds (a meta tag, so pages without scripts can do it)."""
    nav = "".join(f'<a href="{h}"{" class=on" if h == active else ""}>{esc(n)}</a>' for h, n in NAV)
    flash = ""
    if msg:
        flash = f'<div class="card banner {"bad" if level == "err" else "good"}" role="status">{esc(msg)}</div>'
    tags = "".join(f'<script src="{esc(x)}" defer></script>' for x in scripts if x.startswith("/static/"))
    tags += f'<meta http-equiv="refresh" content="{int(refresh_s)}">' if refresh_s else ""
    cls = f' class="{esc(main_class)}"' if main_class else ""
    return (f'<!doctype html><html lang="{esc(lang)}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            f"<title>{esc(title)} - AI Stock Scanner</title><style>{CSS}{extra_css}</style>{tags}</head><body>"
            f'<header><b>AI Stock Scanner</b><nav>{nav}</nav></header><main{cls}>{flash}<h1>{esc(title)}</h1>{body}'
            f'<footer>Analysis only. Nothing on these screens is an order, advice or a promise about price. Prices are vendor '
            f"end-of-day estimates. This page is served only to this computer.</footer></main></body></html>")


def field(name: str, label: str, kind: str = "text", value="", options=None, required=False, extra="") -> str:
    req = " required" if required else ""
    if kind == "checkbox":
        return f'<label style="flex-direction:row;gap:.4rem;align-items:center"><input type="checkbox" name="{esc(name)}" value="1" style="min-width:0"> {esc(label)}</label>'
    if kind == "select":
        opts = "".join(f'<option value="{esc(v)}"{" selected" if v == value else ""}>{esc(t)}</option>' for v, t in options or [])
        return f'<label>{esc(label)}<select name="{esc(name)}"{req}>{opts}</select></label>'
    if kind == "textarea":
        return f'<label style="flex:1 1 100%">{esc(label)}<textarea name="{esc(name)}" maxlength="4000"{req}>{esc(value)}</textarea></label>'
    return f'<label>{esc(label)}<input type="{kind}" name="{esc(name)}" value="{esc(value)}"{req} {extra}></label>'


def form(action: str, token: str, nxt: str, fields: list[str], button: str, *, hidden: dict | None = None, secondary: bool = False) -> str:
    hid = "".join(f'<input type="hidden" name="{esc(k)}" value="{esc(v)}">' for k, v in {"_token": token, "_next": nxt, **(hidden or {})}.items())
    return (f'<form method="post" action="/act/{esc(action)}" autocomplete="off">{hid}<div class="row">{"".join(fields)}'
            f'<button type="submit"{" class=sec" if secondary else ""}>{esc(button)}</button></div></form>')


def tag(sev: str, text: str | None = None) -> str:
    return f'<span class="tag {esc(sev)}">{esc(text or sev)}</span>'


# ------------------------------------------------------------------------------------------------ overview
def overview(c: dict) -> str:
    out = []
    fr = c["freshness"]
    if fr.get("status") != "FRESH":
        why = ("no price data on disk" if fr.get("status") == "EMPTY" else
               f"latest bar {esc(fr.get('latest_bar'))}, expected {esc(fr.get('expected_session'))} ({esc(fr.get('sessions_behind'))} session(s) behind)")
        ing = c.get("last_ingest")
        extra = (f" Last refresh attempt: {esc(ing['status'])}" + (f" ({esc(ing['error_code'])})" if ing.get("error_code") else "") + "."
                 if ing else "")
        out.append(f'<div class="card banner bad"><b>Prices are stale:</b> {why}. Nothing below is current until the data refresh works.{extra}</div>')
    else:
        out.append(f'<div class="card banner good">Prices are current to the close of {esc(fr.get("latest_bar"))}.</div>')
    b = c["backup"]
    cls = " bad" if b["state"] in ("none", "stale") else (" good" if not b.get("same_drive") and (b.get("drill") or {}).get("passed") else "")
    out.append(f'<div class="card banner{cls}">{esc(c["backup_line"])}</div>')

    out.append("<h2>Holdings needing review</h2>")
    alarms = [s for s in c["statuses"] if s["state"] in ALARMS]
    if not c["statuses"]:
        out.append('<div class="card">No open positions recorded. <a href="/holdings">Record a trade</a>.</div>')
    elif not alarms:
        out.append(f'<div class="card">None of your {len(c["statuses"])} position(s) meets an exit condition on the latest data.</div>')
    for s in sorted(alarms, key=lambda x: x["ticker"]):
        sell = s.get("sellable_next_open")
        out.append(f'<div class="card">{tag("HIGH")} <b>{esc(s["ticker"])}</b> {esc(s["state"])} '
                   f'<span class="mut">qty {s["quantity"]:,}</span><ul>' + "".join(f"<li>{esc(r)}</li>" for r in s["reasons"][:3]) + "</ul>"
                   + (f'<div class="small">Sellable at the next open ({esc(s["next_open"])}): {sell:,} of {s["quantity"]:,}'
                      + ("; a review does not mean you can sell today." if sell < s["quantity"] else ".") + "</div>" if sell is not None else "")
                   + "</div>")
    lack = [s for s in c["statuses"] if s["state"] == "INSUFFICIENT_DATA"]
    if lack:
        out.append(f'<div class="card">{tag("MEDIUM")} Cannot be evaluated: {esc(", ".join(s["ticker"] for s in lack))} (see <a href="/holdings">Holdings</a>).</div>')

    out.append("<h2>Conditional buy setups for the next session</h2>")
    if c["setups"]:
        rows = "".join(f'<tr><td><a href="/plan?key={esc(_q(p["plan_key"]))}">{esc(p["ticker"])}</a></td><td>{esc(p["entry_session"])}</td>'
                       f'<td class="n">{p["entry_cap_vnd"]:,}</td><td class="n">{money(p["stop_vnd"])}</td><td>{esc(size_brief(p))}</td></tr>'
                       for p in c["setups"])
        out.append(f'<table><tr><th>Ticker</th><th>Entry session</th><th>Buy only at or below</th><th>Stop (experimental)</th><th>Size</th></tr>{rows}</table>'
                   '<p class="small mut">For review; not orders. Above the band at the open: skip, do not chase.</p>')
    else:
        out.append('<div class="card">None saved. An empty list says nothing about the market. Plans are made by the daily run (<code>ai-scanner run</code>).</div>')

    n = c["unread"]
    out.append(f'<h2>Inbox</h2><div class="card">{n} unread alert(s). <a href="/inbox">Open the inbox</a>.</div>')
    if c.get("digest"):
        out.append(f'<details class="card"><summary>Latest end-of-day digest (session {esc(c["digest"]["session"])})</summary><pre>{esc(c["digest"]["text"])}</pre></details>')
    return "".join(out)


def _q(s: str) -> str:
    from urllib.parse import quote
    return quote(s, safe="")


# ------------------------------------------------------------------------------------------------ holdings
def holdings(c: dict, token: str) -> str:
    out = []
    ss = c["statuses"]
    if not ss:
        out.append('<div class="card">No open positions recorded. Record a fill below.</div>')
    else:
        order = {"HIGH": 0, "MEDIUM": 1, "INFO": 2}
        rows = []
        for s in sorted(ss, key=lambda x: (order[x["severity"]], x["ticker"])):
            dist = s.get("distance_to_stop_pct")
            notes = "; ".join(FLAG_TEXT.get(f, f) for f in s["flags"])
            rows.append(
                f'<tr><td><b>{esc(s["ticker"])}</b></td><td>{tag(s["severity"], s["state"])}</td><td class="n">{s["quantity"]:,}</td>'
                f'<td class="n">{money(s["avg_cost_vnd"])}</td><td class="n">{money(s["mark_vnd"])}<br><span class="mut small">{esc(s["mark_date"] or "no bar")}</span></td>'
                f'<td class="n">{"n/a" if s["unrealised_pct"] is None else f"{s["unrealised_pct"]:+.2f}%"}</td>'
                f'<td class="n">{money(s["stop_vnd"])}<br><span class="mut small">{"" if dist is None else f"{dist:.1f}% below" if dist >= 0 else f"mark {-dist:.1f}% under"}</span></td>'
                f'<td class="n">{"n/a" if s["sellable_next_open"] is None else f"{s["sellable_next_open"]:,}"}<br><span class="mut small">at {esc(s["next_open"])}</span></td>'
                f'<td class="small">{esc(notes)}</td></tr>')
        out.append('<table><tr><th>Ticker</th><th>State</th><th>Qty</th><th>Avg cost</th><th>Mark</th><th>P&amp;L</th><th>Stop</th>'
                   f'<th>Sellable next open</th><th>Notes</th></tr>{"".join(rows)}</table>')
        out.append('<p class="small mut">End-of-day estimates. A sale could only happen at a later open, possibly at a worse price. '
                   'Trailing and default-target rules are experimental.</p>')
        out.append("<h2>Details</h2>")
        for s in sorted(ss, key=lambda x: (order[x["severity"]], x["ticker"])):
            out.append(f'<details class="card"><summary><b>{esc(s["ticker"])}</b> {esc(s["state"])}</summary><pre>{esc(render_status_dict(s))}</pre></details>')
    out.append(rebase_notices(c.get("rebased") or [], token, "/holdings"))
    for t, q in c["untracked"]:
        out.append(f'<div class="card banner">{esc(t)}: the broker shows {q:,} shares that are not in your ledger. Record the trades below.</div>')

    nxt = "/holdings"
    out.append("<h2>Record a trade</h2><p class='small mut'>What you actually did at your broker. Prices are whole VND per share (25450, not 25.45). Fee and tax only if the broker confirmation shows them.</p>")
    out.append(form("trade_add", token, nxt, [
        field("ticker", "Ticker", required=True, extra='maxlength="12" style="text-transform:uppercase"'),
        field("side", "Side", "select", "buy", [("buy", "Buy"), ("sell", "Sell")]),
        field("date", "Trade date", "date", c["today"], required=True), field("qty", "Quantity", "number", "", required=True, extra='min="1"'),
        field("price", "Price (VND)", "number", "", required=True, extra='min="1"'), field("fee", "Fee (VND)", "number", "", extra='min="0"'),
        field("tax", "Sale tax (VND)", "number", "", extra='min="0"'), field("note", "Note"),
        field("allow_unknown", "Allow a ticker not in the price list", "checkbox")], "Record trade"))
    tick = [(t, t) for t in sorted({s["ticker"] for s in ss})]
    out.append("<h2>Save a stop (and optional target, time exit)</h2>")
    out.append(form("plan_set", token, nxt, [
        field("ticker", "Ticker", required=True, extra='maxlength="12"' + (' list="held"' if tick else "")),
        field("stop", "Stop (VND)", "number", "", required=True, extra='min="1"'), field("target", "Target (VND)", "number", "", extra='min="1"'),
        field("time_exit", "Time exit (sessions)", "number", "", extra='min="2"'), field("note", "Note")], "Save plan"))
    out.append("<datalist id='held'>" + "".join(f"<option value='{esc(t)}'>" for t, _ in tick) + "</datalist>")
    out.append("<h2>What your broker app shows</h2><p class='small mut'>The live bound on how many shares you can sell. Recommended after every buy.</p>")
    out.append(form("broker_set", token, nxt, [
        field("ticker", "Ticker", required=True, extra='maxlength="12" list="held"'), field("as_of", "As of", "date", c["today"], required=True),
        field("qty", "Quantity held", "number", "", required=True, extra='min="0"'),
        field("sellable", "Sellable now", "number", "", required=True, extra='min="0"')], "Save broker figures"))
    return "".join(out)


def render_status_dict(s: dict) -> str:
    from ai_stock_scanner.holdings.monitor import HoldingStatus
    return render_status(HoldingStatus(**s))


# ------------------------------------------------------------------------------------------------ plans
def plans(c: dict) -> str:
    rows = "".join(
        f'<tr><td>{esc(p["entry_session"])}</td><td><a href="/plan?key={esc(_q(p["plan_key"]))}"><b>{esc(p["ticker"])}</b></a></td>'
        f'<td>{esc(st)}</td><td class="n">{p["entry_cap_vnd"]:,}</td><td class="n">{money(p["stop_vnd"])}</td><td>{esc(size_brief(p))}</td></tr>'
        for p, st in c["rows"])
    table = (f'<table><tr><th>Entry session</th><th>Ticker</th><th>Status</th><th>Buy only at or below</th><th>Stop</th><th>Size</th></tr>{rows}</table>'
             if rows else '<div class="card">No buy plans saved.</div>')
    return (table + '<h2>How plans are made</h2><div class="card small">The daily run (<code>ai-scanner run</code>) makes them from the '
            "strongest candidates (RS20), and only from current prices. In a weak market each plan carries a warning. A plan is a "
            "conditional setup for review, not an order and not advice; every plan lists reasons not to act.</div>")


def backtest(c: dict) -> str:
    """The Kiểm nghiệm page (spec v6 F21): is the filter still working, the newest report, and the earlier runs."""
    if not c["runs"]:
        return ('<div class="card">Chưa có lần kiểm nghiệm nào. Chạy <code>ai-scanner backtest run</code> (vài phút), hoặc đăng ký lịch thứ Bảy: '
                "<code>ai-scanner schedule xml --task backtest --out backtest.xml</code>.</div>")
    s = c["status"]
    card = ('<div class="card banner">Phương pháp đang dùng chưa được kiểm nghiệm. Chạy <code>ai-scanner backtest run</code>.</div>' if not s else
            f'<div class="card banner {"bad" if s["state"] == "DECAY" else "good" if s["state"] == "PASS" else ""}"><b>Phương pháp đang dùng: '
            f'{esc(METHOD_TEXT[s["state"]])}</b> · 126 phiên gần nhất đã có kết quả, dữ liệu tới {esc(s["data_to"])}.<br><span class="small">'
            "Công cụ chỉ báo, không tự đổi tham số hay phương pháp.</span></div>")
    rows = "".join(f'<tr><td class="n">{r["id"]}</td><td>{esc(r["created_at"][:10])}</td><td>{esc(r["method"])}</td><td>{esc(r["data_to"])}</td>'
                   f'<td>{esc(METHOD_TEXT.get((r["summary"].get("status") or {}).get("state"), "—"))}</td><td class="n">{r["n_tried"]}</td></tr>' for r in c["runs"])
    card += ('<details class="card"><summary>Cách đọc</summary><p>Mỗi phiên trong quá khứ, công cụ chọn mã đúng như hằng ngày, mua ở giá mở cửa phiên sau '
             "nếu không vượt giá vào tối đa, bán ở giá mở cửa sau 10 phiên, trừ phí, thuế và trượt giá.</p><p><b>Vượt trội</b>: lợi nhuận đó trừ mức trung "
             "bình của mọi mã đủ điều kiện. <b>Khoảng 95%</b>: khoảng mà mức vượt trội thật có thể nằm trong; chứa số 0 nghĩa là chưa chứng minh được. "
             "<b>Sụt giảm</b>: lần giảm sâu nhất từ đỉnh. <b>ĐẠT</b>: cả khoảng nằm trên 0. <b>SUY GIẢM</b>: cả khoảng nằm dưới 0, hoặc sụt giảm quá 1,5 lần mức "
             "tệ nhất ở vùng phát triển.</p></details>")
    return (f'{card}<h2>Báo cáo mới nhất</h2><pre style="overflow:auto">{esc(c["text"])}</pre><h2>Các lần kiểm nghiệm</h2><table><tr><th>Số</th><th>Ngày chạy</th>'
            f"<th>Phương pháp</th><th>Dữ liệu tới</th><th>Trạng thái</th><th>Số cấu hình đã thử</th></tr>{rows}</table>")


def plan_detail(plan: dict, status: str, token: str, today: str) -> str:
    key = plan["plan_key"]
    out = [f'<p><a href="/plans">&larr; all plans</a> &nbsp; Status: <b>{esc(status)}</b></p><pre>{esc(render_plan(plan, status))}</pre>']
    nxt = f"/plan?key={_q(key)}"
    pers = plan["sizing"]["personal"]
    if status in ("ENTRY_SETUP", "EXPIRED"):
        out.append("<h2>Record the fill</h2><p class='small mut'>Only if you actually bought. The stop and time exit are saved for monitoring, and any deviation from the plan is recorded in the journal.</p>")
        out.append(form("trade_add", token, nxt, [
            field("ticker", "Ticker", value=plan["ticker"], required=True, extra="readonly"), field("side", "Side", "select", "buy", [("buy", "Buy")]),
            field("date", "Trade date", "date", plan["entry_session"] if status == "ENTRY_SETUP" else today, required=True),
            field("qty", "Quantity", "number", pers["q_allowed"] if pers["status"] == "OK" and pers["q_allowed"] else "", required=True, extra='min="1"'),
            field("price", "Price (VND)", "number", "", required=True, extra='min="1"'), field("fee", "Fee (VND)", "number", "", extra='min="0"'),
            field("note", "Note")], "Record fill", hidden={"plan": key}))
    if status == "ENTRY_SETUP":
        out.append("<h2>Not buying</h2>")
        out.append(form("plan_outcome", token, nxt, [
            field("action", "What happened", "select", "skip_gap", [("skip_gap", "Opened above the band: skipped, no chasing"), ("skip", "Skipped (other reason)"), ("cancel", "Cancelled by me")]),
            field("reason", "Reason (optional)")], "Record", hidden={"key": key}, secondary=True))
    return "".join(out)


# ------------------------------------------------------------------------------------------------ inbox
def inbox(c: dict, token: str) -> str:
    from ai_stock_scanner.alerts.inbox import render_item
    out = [f'<p class="small mut">{"Showing all items." if c["all"] else "Unread items, HIGH first."} '
           f'<a href="/inbox{"" if c["all"] else "?all=1"}">{"unread only" if c["all"] else "include read"}</a>. Acknowledging hides an item; it never deletes it, '
           "and a new state change always raises a new alert.</p>"]
    if not c["items"]:
        out.append('<div class="card">Nothing here.</div>')
    else:
        unread = [i for i in c["items"] if not i["acked"]]
        if unread:
            out.append(form("inbox_ack", token, "/inbox", [], "Acknowledge all unread", hidden={"key": "all"}, secondary=True))
        for i in c["items"]:
            out.append(f'<div class="card">{tag(i["severity"])}<pre>{esc(render_item(i))}</pre>'
                       + ("" if i["acked"] else form("inbox_ack", token, "/inbox", [], "Acknowledge", hidden={"key": i["key"]}, secondary=True)) + "</div>")
    return "".join(out)


# ------------------------------------------------------------------------------------------------ journal
def journal(c: dict, token: str) -> str:
    out = ["<h2>Add a note</h2>", form("note_add", token, "/journal", [
        field("session", "Session", "date", c["today"], required=True), field("body", "Why you acted, what you saw", "textarea", required=True)], "Save note")]
    out.append("<h2>Trades</h2>")
    if c["trades"]:
        rows = []
        for t in reversed(c["trades"]):
            v = t["trade_id"] in c["voided"]
            link = c["links"].get(t["trade_id"])
            dev = "; ".join(d["code"] for d in link) if link else ""
            act = "VOIDED" if v else form("trade_void", token, "/journal", [field("reason", "Reason", required=True)], "Void", hidden={"trade_id": t["trade_id"]}, secondary=True)
            rows.append(f'<tr><td>{t["trade_id"]}</td><td>{esc(t["trade_date"])}</td><td>{esc(t["side"])}</td><td>{esc(t["ticker"])}</td>'
                        f'<td class="n">{t["quantity"]:,}</td><td class="n">{t["price_vnd"]:,}</td><td class="n">{money(t["fee_vnd"])}</td>'
                        f'<td class="small">{"from a plan" if link is not None else ""}{": " + esc(dev) if dev else ""}</td><td>{act}</td></tr>')
        out.append(f'<table><tr><th>#</th><th>Date</th><th>Side</th><th>Ticker</th><th>Qty</th><th>Price</th><th>Fee</th><th>Plan</th><th></th></tr>{"".join(rows)}</table>')
    else:
        out.append('<div class="card">No trades recorded.</div>')
    out.append("<h2>Notes</h2>")
    out += [f'<div class="card"><b>{esc(n["session_date"])}</b><pre>{esc(n["body"])}</pre></div>' for n in c["notes"]] or ['<div class="card">No notes yet.</div>']
    out.append("<h2>Watchlist</h2><p class='small mut'>Names to keep prices fresh for. Watching a name never means you own it.</p>")
    out.append(", ".join(f"<b>{esc(w)}</b>" for w in c["watch"]) or "<span class='mut'>empty</span>")
    out.append(form("watch_add", token, "/journal", [field("ticker", "Add ticker", required=True, extra='maxlength="12"'), field("note", "Note")], "Add"))
    if c["watch"]:
        out.append(form("watch_remove", token, "/journal", [field("ticker", "Remove", "select", c["watch"][0], [(w, w) for w in c["watch"]])], "Remove", secondary=True))
    return "".join(out)


# ------------------------------------------------------------------------------------------------ system
def _minutes(s: int | None) -> str:
    h, m = divmod(round((s or 0) / 60), 60)
    return f"{h} h {m:02d} min" if h else f"{m} min"


def session_line(ses: dict | None) -> str:
    """The data source's session (spec v2 F7.2) in one English line; empty when the source needs none."""
    st, src = (ses or {}).get("state"), (ses or {}).get("source")
    if st in ("OK", "SOON"):
        return (f"{src} session valid until {ses['expires_at'][11:16]} {ses['expires_at'][8:10]}/{ses['expires_at'][5:7]} "
                f"({ses['hours_left']} h left)" + (": open a new one soon with `vnstock auth " + src + "` in your own terminal."
                                                   if st == "SOON" else "."))
    if st == "EXPIRED":
        return (f"{src} session has EXPIRED: no new prices until you open one with `vnstock auth {src}` in your own terminal "
                "(the OTP is typed there, never here).")
    if st == "UNKNOWN":
        return f"{src} session: cannot be read (the rest of the tool works as usual)."
    return ""


def key_line(key: dict | None) -> str:
    """The financial-statement source's key countdown (spec v3 S11a) in one English line; empty when nothing expires."""
    st, src = (key or {}).get("state"), (key or {}).get("source")
    if st == "UNKNOWN":
        return f"{src} key: its expiry cannot be read (statements already stored stay usable)."
    if st not in ("OK", "SOON", "DUE"):
        return ""
    renew = (f" Create a new key on the {src.upper()} site, then store it with `vnstock keys set {src}` in your own terminal "
             "(never in this tool or its config file).")
    if st == "DUE":
        return f"{src} key expired on {key['due_on']}: financial statements cannot be fetched." + renew
    return f"{src} key valid until {key['due_on']} ({key['days_left']} day(s) left)." + (renew if st == "SOON" else "")


def channel_line(o: dict) -> str:
    """One phone channel (spec v4 F13.5) in one English line. Never shows a token or chat id: neither is in the database."""
    if not o["on"]:
        return f"{o['title']}: off."
    if o["blocked"]:
        return (f"{o['title']}: STOPPED after three refusals (wrong token or chat). Run `ai-scanner alerts setup {o['channel']}` "
                "in your own terminal.")
    return (f"{o['title']}: on, detail level {o['level']}, last message {o['last_sent'] or 'none yet'}" + (" UTC" if o["last_sent"] else "")
            + (f"; last error {o['last_error']}" if o["last_error"] else "")
            + (f"; {o['unsent_high']} HIGH alert(s) not sent" if o["unsent_high"] else "") + ".")


def rebase_notices(items: list[dict], token: str, nxt: str) -> str:
    """Held names whose price history was replaced after the oldest open lot (spec v3 A-F6-a), each with a "Seen" button."""
    return "".join(
        f'<div class="card banner"><b>{esc(n["ticker"])}</b>: price history adjusted on {esc(n["rebase_date"])} (dividend, bonus '
        f'or split). Your cost from {esc(n["opened_on"])} is NOT adjusted, so mark, P&amp;L and the stop distance compare an '
        "adjusted price with an unadjusted cost. Check the corporate action and update the stop if needed."
        + form("rebase_ack", token, nxt, [], "Seen", hidden={"ticker": n["ticker"], "date": n["rebase_date"]}, secondary=True)
        + "</div>" for n in items)


def _tasks(tasks: list[dict]) -> str:
    if not tasks:
        return '<h2>Running now</h2><div class="card mut">Nothing is running.</div>'
    rows = []
    for t in tasks:
        if t["kind"] == "ingest":
            what = (f"Refresh for session {esc(t['session'])}: {t['done']:,}" + (f" of {t['planned']:,}" if t.get("planned") else "")
                    + " symbols fetched" + (f", {t['failed']:,} failed" if t["failed"] else "")
                    + (f", {t['rebased']:,} histories replaced" if t["rebased"] else "")
                    + (f", {t['refused']:,} replacements refused (see the crawl log)" if t["refused"] else "")
                    + (f". About {_minutes(t['eta_s'])} left at this pace." if t.get("eta_s") else "."))
        elif t["kind"] == "fundamentals":
            what = (f"Financial statements: {t['done']:,} of {t['planned']:,} names read" + (f", {t['failed']:,} statement(s) failed" if t["failed"] else "")
                    + (f". About {_minutes(t['eta_s'])} left." if t.get("eta_s") else "."))
        else:
            what = f"Analysis for session {esc(t['session'])}: holdings, market snapshot and plans."
        rows.append(f"<li>{what} <span class='small mut'>Started {esc(t['started_at'])} UTC, {_minutes(t['elapsed_s'])} ago.</span></li>")
    return (f"<h2>Running now</h2><div class='card'><ul>{''.join(rows)}</ul><div class='small mut'>Read-only. This page reloads "
            "itself every 30 seconds while something runs; another refresh or analysis waits until this one ends (a statement "
            "fetch does not hold them up).</div></div>")


def system(c: dict, token: str) -> str:
    ses, key = session_line(c.get("session")), key_line(c.get("key"))
    out = [_tasks(c.get("tasks") or []),
           f'<h2>Data</h2><div class="card"><pre>{esc(c["freshness_text"])}</pre>'
           + (f'<div class="small">Last refresh attempt: {esc(c["last_ingest"]["status"])}'
              + (f' ({esc(c["last_ingest"]["error_code"])})' if c["last_ingest"].get("error_code") else "") + "</div>" if c.get("last_ingest") else "")
           + (f'<div class="small">Data source: {esc(ses)}</div>' if ses else "")
           + (f'<div class="small">Financial statements: {esc(key)}</div>' if key else "") + "</div>"]
    lines = [channel_line(o) for o in c.get("channels") or []]
    out.append('<h2>Phone alerts</h2><div class="card">' + ("<br>".join(esc(x) for x in lines) or "No phone channel is set up.")
               + '<div class="small mut">Set up with <code>ai-scanner alerts setup telegram</code> (or <code>zalo</code>) in your own '
               'terminal; the token is typed there, never here.</div></div>')
    b = c["backup"]
    drill = b.get("drill")
    out.append(f'<h2>Backup</h2><div class="card">{esc(c["backup_line"])}<br><span class="small mut">Location: {esc(c["backup_dir"])}'
               f'. Restore drill: {esc("passed " + drill["at"] if drill and drill.get("passed") else "never passed")}.</span>')
    out.append(form("backup_now", token, "/system", [], "Back up now", secondary=True) + form("backup_drill", token, "/system", [], "Run restore drill", secondary=True))
    out.append('<div class="small mut">Replacing live data from a backup is done from the command line only (<code>ai-scanner backup restore --apply</code>).</div></div>')
    out.append('<h2>Scheduler</h2><div class="card">' + esc(c["scheduler"]) + form("sched_check", token, "/system", [], "Check scheduler", secondary=True)
               + '<div class="small mut">Print the task with <code>ai-scanner schedule xml --out task.xml</code> and register it yourself.</div></div>')
    out.append("<h2>Settings in effect</h2><div class='card small'><ul>" + "".join(f"<li>{esc(x)}</li>" for x in c["settings_notes"]) + "</ul></div>")
    return "".join(out)
