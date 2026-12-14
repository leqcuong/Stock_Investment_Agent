"""HTML for the local screens. Server-rendered, no JavaScript, no external requests (fonts, scripts and images are never
loaded from anywhere). Every dynamic value goes through `esc`. Colour is never the only signal: severity is also written
as a word. Wording follows the rest of the tool: analysis only, nothing here is an order or a recommendation.
"""
from __future__ import annotations

import html

from ai_stock_scanner.holdings.report import FLAG_TEXT, render_status
from ai_stock_scanner.plans.report import render_plan, size_brief

NAV = [("/", "Overview"), ("/holdings", "Holdings"), ("/plans", "Buy plans"), ("/inbox", "Inbox"), ("/journal", "Journal"), ("/system", "System")]
ALARMS = ("INVALIDATED", "EXIT_REVIEW", "TAKE_PROFIT_REVIEW")

CSS = """
:root{--fg:#1d2330;--mut:#5a6275;--bg:#f6f7f9;--card:#fff;--line:#d9dde5;--hi:#b3261e;--med:#8a5a00;--ok:#1b6e3c;--link:#0b57d0}
*{box-sizing:border-box}body{margin:0;font:15px/1.5 system-ui,Segoe UI,Arial,sans-serif;color:var(--fg);background:var(--bg)}
header{background:#1d2330;color:#fff;padding:.6rem 1.2rem;display:flex;gap:1.2rem;align-items:center;flex-wrap:wrap}
header b{font-size:1.05rem}nav a{color:#cfd6e6;text-decoration:none;padding:.25rem .55rem;border-radius:4px}
nav a.on,nav a:hover{background:#34405a;color:#fff}main{max-width:1100px;margin:1rem auto;padding:0 1rem 3rem}
h1{font-size:1.3rem;margin:.2rem 0 .8rem}h2{font-size:1.05rem;margin:1.4rem 0 .5rem}
.card{background:var(--card);border:1px solid var(--line);border-radius:6px;padding:.8rem 1rem;margin:.6rem 0}
.banner{border-left:5px solid var(--med);background:#fff8e6}.banner.bad{border-left-color:var(--hi);background:#fdecea}
.banner.good{border-left-color:var(--ok);background:#eaf6ee}
table{border-collapse:collapse;width:100%;background:var(--card)}th,td{border:1px solid var(--line);padding:.35rem .55rem;text-align:left;vertical-align:top}
th{background:#eef0f5;font-weight:600}td.n{text-align:right;font-variant-numeric:tabular-nums}
.tag{display:inline-block;padding:0 .45rem;border-radius:3px;font-size:.8rem;font-weight:600;border:1px solid currentColor}
.HIGH{color:var(--hi)}.MEDIUM{color:var(--med)}.INFO,.HOLD{color:var(--ok)}.mut{color:var(--mut)}
pre{white-space:pre-wrap;background:#f1f3f8;border:1px solid var(--line);border-radius:4px;padding:.6rem;margin:.4rem 0;font:13px/1.45 Consolas,monospace}
form{margin:.4rem 0}.row{display:flex;gap:.7rem;flex-wrap:wrap;align-items:flex-end}.row label{display:flex;flex-direction:column;font-size:.82rem;color:var(--mut)}
input,select,textarea{font:inherit;padding:.3rem .4rem;border:1px solid #aab1c1;border-radius:4px;min-width:7rem}textarea{width:100%;min-height:4rem}
button{font:inherit;padding:.35rem .9rem;border:1px solid #2b4a9a;background:#2b4a9a;color:#fff;border-radius:4px;cursor:pointer}
button.sec{background:#fff;color:#2b4a9a}a{color:var(--link)}details summary{cursor:pointer}small,.small{font-size:.85rem}
footer{color:var(--mut);font-size:.85rem;margin-top:2rem}
"""


def esc(x) -> str:
    return html.escape("" if x is None else str(x), quote=True)


def money(v) -> str:
    return "n/a" if v is None else f"{v:,.0f}"


def layout(title: str, active: str, body: str, *, msg: str | None = None, level: str = "ok") -> str:
    nav = "".join(f'<a href="{h}"{" class=on" if h == active else ""}>{esc(n)}</a>' for h, n in NAV)
    flash = ""
    if msg:
        flash = f'<div class="card banner {"bad" if level == "err" else "good"}" role="status">{esc(msg)}</div>'
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            f"<title>{esc(title)} - AI Stock Scanner</title><style>{CSS}</style></head><body>"
            f'<header><b>AI Stock Scanner</b><nav>{nav}</nav></header><main>{flash}<h1>{esc(title)}</h1>{body}'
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
        out.append('<div class="card">None saved. An empty list says nothing about the market. Plans are built with <code>ai-scanner buy scan</code>.</div>')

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
    return (table + '<h2>How plans are made</h2><div class="card small">Plans come from the baseline ranking (RS20). Run the scan in the vnstock '
            "environment, then <code>ai-scanner buy scan</code> here. Stale data is shown as a preview and never saved. A plan is a "
            "conditional setup for review, not an order and not advice; every plan lists reasons not to act.</div>")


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
def system(c: dict, token: str) -> str:
    out = [f'<h2>Data</h2><div class="card"><pre>{esc(c["freshness_text"])}</pre>'
           + (f'<div class="small">Last refresh attempt: {esc(c["last_ingest"]["status"])}'
              + (f' ({esc(c["last_ingest"]["error_code"])})' if c["last_ingest"].get("error_code") else "") + "</div>" if c.get("last_ingest") else "") + "</div>"]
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
