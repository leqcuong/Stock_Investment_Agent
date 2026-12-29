"""HTML of the decision board `/board` (spec v2 F1). Vietnamese (D6).

Server-rendered from the latest stored snapshot: groups on the left, the selected group's list, then the selected stock
(chart, commentary by block, checklist C1-C7). Everything is addressed by the URL (`?g=&t=&s=&d=&x=&i=`), no cookie;
`g=sector` lists the ICB level-2 sectors and `i` picks one. The only
script is /static/board.js, which draws the chart from /api/bars; without it the page still works except the chart.
Every dynamic value goes through `esc`. Colours follow the Vietnamese convention and are never the only signal (signs and
words are always printed). "x/7" and the comment column cannot be sorted: they describe, they do not rank.
"""
from __future__ import annotations

from urllib.parse import urlencode

from ai_stock_scanner.analysis import commentary as cm
from ai_stock_scanner.analysis import fundamentals as fu
from ai_stock_scanner.analysis.market import sector_name
from ai_stock_scanner.plans.results import SMALL_SAMPLE
from ai_stock_scanner.ui.views import esc, form

GROUPS = (("holding_review", "Vị thế cần xem"), ("holding", "Vị thế đang nắm"), ("setup", "Thiết lập mua phiên tới"),
          ("candidate", "Ứng viên"), ("near", "Gần đạt"), ("sector", "Theo ngành"),
          ("watch_setup", "Đạt thiết lập"), ("watch_wait", "Chờ"), ("watch_weak", "Yếu đi"), ("watch_nodata", "Thiếu dữ liệu"),
          ("watch_held", "Đang nắm giữ"), ("data", "Dữ liệu cần chú ý"), ("all", "Tất cả mã"), ("results", "Kết quả kế hoạch"))
HEADERS = {"candidate": "Quét thị trường", "watch_setup": "Theo dõi"}          # a heading above these groups
SUB = {"candidate", "near", "sector"} | {g for g, _ in GROUPS if g.startswith("watch_")}
GROUP_NAMES = {g: (("Theo dõi · " if g.startswith("watch_") else "Quét thị trường · ") + n if g in SUB else n) for g, n in GROUPS}
RESULT_TEXT = {"FILLED": "Khớp ở giá mở cửa", "NOT_FILLED": "Bỏ qua: mở cửa vượt giá vào", "ENTRY_UNOBSERVED": "Không có giá phiên vào",
               "CA_UNRESOLVED": "Giá đã điều chỉnh lại (CA): không đo", "NOT_MATURED": "Chưa tới phiên thoát"}
SCAN_TEXT = {"PARTIAL_RANKING": "Xếp hạng một phần", "INSUFFICIENT_CROSS_SECTION": "Chưa đủ mã để xếp hạng",
             "STALE": "Giá cũ", "NO_CANDIDATES": "Không có ứng viên", "OK": "Có ứng viên"}
EXCHANGES = ("HOSE", "HNX", "UPCOM")
# (sort key, header, metric or None, sortable)
COLUMNS = (("t", "Mã", None, True), ("x", "Sàn", "exchange", True), ("p", "Giá", "close", True), ("c", "% ngày", "chg_1d", True),
           ("r", "RS20", "rs20_pct", True), ("s", "so SMA20", "dist_sma_20", True), ("a", "ATR14", "atr14_pct", True),
           ("v", "GTGD20", "turnover20_vnd", True), ("k", "x/7", None, False), ("m", "Nhận xét", None, False))
SORT_KEY = {k: m for k, _, m, ok in COLUMNS if ok}
TABS = (("cm", "Nhận xét & 7 tiêu chí"), ("ov", "Tổng quan"), ("fin", "Tài chính"))
DEFAULT_TAB = "cm"
RANGES = (("3M", "3T"), ("6M", "6T"), ("1Y", "1N"), ("3Y", "3N"), ("ALL", "Tất cả"))
ATTRIBUTION = "Biểu đồ: TradingView Lightweight Charts™, Copyright (c) 2026 TradingView, Inc. (Apache-2.0)."

CSS = """
main.board{max-width:none;margin:0;padding:.6rem 1rem 2rem}
.top{display:flex;gap:1.1rem;flex-wrap:wrap;align-items:center;background:var(--surface);border:1px solid var(--line);border-radius:6px;padding:.4rem .8rem}
.cards{display:flex;gap:.6rem;flex-wrap:wrap;margin-top:.6rem}
.ixc{background:var(--surface);border:1px solid var(--line);border-radius:6px;padding:.35rem .7rem;display:flex;gap:.7rem;align-items:center}
.ixc b{display:block;font-size:.78rem;color:var(--mut);font-weight:600}.ixc .v{font-variant-numeric:tabular-nums}
.breadth{flex:1 1 15rem;background:var(--surface);border:1px solid var(--line);border-radius:6px;padding:.35rem .7rem;font-size:.85rem}
.bar{display:flex;height:8px;border-radius:4px;overflow:hidden;margin-top:.35rem;background:var(--hover)}
.bar .u{background:var(--up)}.bar .f{background:var(--ref)}.bar .d{background:var(--down)}
.grid{display:grid;grid-template-columns:220px minmax(0,1fr) 300px;gap:.8rem;margin-top:.6rem;align-items:start}
@media (max-width:1200px){.grid{grid-template-columns:220px minmax(0,1fr)}.side{grid-column:1 / -1}}
@media (max-width:800px){.grid{grid-template-columns:1fr}}
.groups{margin:0}.groups a{display:flex;justify-content:space-between;padding:.3rem .55rem;border-radius:4px;text-decoration:none;color:var(--fg)}
.groups a.on{background:var(--brand);color:#fff}.groups a:hover:not(.on){background:var(--hover)}.groups .warn{color:var(--down);font-weight:600}
.groups a.on.warn{color:#fff}.groups a.sub{padding-left:1.3rem}.groups .hd{padding:.45rem .55rem .1rem;font-weight:600;color:var(--mut)}
.list{max-height:42vh;overflow:auto;border:1px solid var(--line);border-radius:6px}
.list table{border:0}.list th{position:sticky;top:0;z-index:1}.list th a{color:inherit;text-decoration:none}.list tr.sel td{background:var(--sel)}
td.cm{max-width:28rem;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.quote{display:flex;flex-wrap:wrap;gap:.2rem 1rem;align-items:baseline;margin:.2rem 0}.quote .px{font-size:1.6rem;font-weight:700;font-variant-numeric:tabular-nums}
.kv{display:grid;grid-template-columns:repeat(auto-fill,minmax(10.5rem,1fr));gap:.15rem 1.2rem;margin:.4rem 0;font-size:.86rem}
.kv div{display:flex;justify-content:space-between;gap:.5rem;border-bottom:1px dashed var(--line);padding:.1rem 0}
.kv div span:first-child{color:var(--mut)}.kv div span:last-child{font-variant-numeric:tabular-nums;text-align:right}
.tools{display:flex;gap:.35rem;flex-wrap:wrap;align-items:center;margin:.3rem 0}.tools button{padding:.12rem .55rem;font-size:.82rem}
.tools .sep{width:1px;height:1.2rem;background:var(--line);margin:0 .2rem}
#chart{height:460px;background:var(--surface);border:1px solid var(--line);border-radius:6px}
#legend{font-size:.8rem;min-height:1.3rem;font-variant-numeric:tabular-nums;color:var(--mut)}
.tabs{display:flex;gap:.2rem;border-bottom:1px solid var(--line);margin:.9rem 0 .4rem}
.tabs a{padding:.35rem .8rem;text-decoration:none;color:var(--mut);border-bottom:2px solid transparent}.tabs a.on{color:var(--fg);border-bottom-color:var(--brand)}
.side .card{margin:0 0 .8rem}.side h3{margin:.1rem 0 .4rem}.side table td,.side table th{padding:.2rem .35rem;font-size:.84rem}
.side summary{font-weight:600;padding:.15rem 0}
.sbar{display:grid;grid-template-columns:9rem 1fr 3.8rem;gap:.4rem;align-items:center;font-size:.8rem;padding:.1rem 0}
.sbar a{color:var(--fg);text-decoration:none;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.track{position:relative;height:8px;background:var(--hover);border-radius:4px}.track span{position:absolute;top:0;height:8px;border-radius:4px}
.track .zero{left:50%;width:1px;background:var(--mut)}
.blk h3{font-size:.95rem;margin:.8rem 0 .2rem}.blk ul{margin:.1rem 0;padding-left:1.2rem}
.cols{display:grid;grid-template-columns:1fr 1fr;gap:.8rem}@media (max-width:1000px){.cols{grid-template-columns:1fr}}
.filters a{margin-right:.5rem}
"""


def url(g: str, t: str | None = None, s: str | None = None, d: str | None = None, x: str | None = None,
        i: str | None = None, tab: str | None = None) -> str:
    q = {k: v for k, v in (("g", g), ("t", t), ("s", s), ("d", d), ("x", x), ("i", i), ("tab", tab if tab != DEFAULT_TAB else None)) if v}
    return "/board?" + urlencode(q)


def default_group(counts: dict) -> str:
    for g, _ in GROUPS:
        if counts.get(g):
            return g
    return "all"


def _price_class(m: dict) -> str:
    if m.get("at_ceiling"):
        return "ce"
    if m.get("at_floor"):
        return "fl"
    c = m.get("chg_1d")
    return "" if c is None else "up" if c > 0 else "dn" if c < 0 else "ref"


def _cell(m: dict, metric: str) -> str:
    v = m.get(metric)
    if v is None:
        return "—"
    if metric == "close":
        return cm.vnd(v * 1000)
    if metric in ("chg_1d", "dist_sma_20"):
        return cm.pct(v)
    if metric == "atr14_pct":
        return cm.pct(v, sign=False)
    if metric == "rs20_pct":
        return cm.num(v, 0)
    if metric == "turnover20_vnd":
        return cm.bn(v)
    return str(v)


def sort_rows(rows: list[dict], s: str | None, d: str | None, x: str | None) -> list[dict]:
    if x in EXCHANGES:
        rows = [r for r in rows if r["metrics"].get("exchange") == x]
    metric = SORT_KEY.get(s or "t")
    if metric is None:                                           # "t": by ticker
        return sorted(rows, key=lambda r: r["symbol"], reverse=d == "desc")
    known = [r for r in rows if r["metrics"].get(metric) is not None]
    unknown = [r for r in rows if r["metrics"].get(metric) is None]
    return sorted(known, key=lambda r: (r["metrics"][metric], r["symbol"]), reverse=d == "desc") + unknown   # unknown last


def _cls(chg) -> str:
    return "" if chg is None else "up" if chg > 0 else "dn" if chg < 0 else "ref"


def spark(values: list[float], cls: str, w: int = 96, h: int = 28) -> str:
    """A server-drawn sparkline (inline SVG: nothing is loaded). Decorative: the card prints the numbers."""
    if len(values) < 2:
        return ""
    lo, hi = min(values), max(values)
    span = (hi - lo) or 1
    pts = " ".join(f"{i * (w - 2) / (len(values) - 1) + 1:.1f},{h - 2 - (v - lo) / span * (h - 4):.1f}" for i, v in enumerate(values))
    color = {"up": "var(--up)", "dn": "var(--down)"}.get(cls, "var(--ref)")
    return (f'<svg width="{w}" height="{h}" viewBox="0 0 {w} {h}" aria-hidden="true" focusable="false">'
            f'<polyline points="{pts}" fill="none" stroke="{color}" stroke-width="1.4"/></svg>')


def _cards(ctx: dict) -> str:
    """Index cards (last close, change, 30-session sparkline) and the day's advancers / unchanged / decliners."""
    m = ctx["context"]["market"]
    out = []
    for ix in m.get("strip", []):
        if ix.get("close") is None:
            continue
        chg = ix.get("chg_1d")
        out.append(f'<div class="ixc"><div><b>{esc(ix["symbol"])}</b><span class="v">{esc(cm.num(ix["close"], 2))}</span> '
                   f'<span class="{_cls(chg)}">{esc(cm.pct(chg) if chg is not None else "")}</span></div>'
                   f'{spark(ix.get("spark") or [], _cls(chg))}</div>')
    day = m.get("day")
    if day and day["priced"]:
        n = day["priced"]
        out.append(f'<div class="breadth"><span class="up">Tăng {day["up"]}</span> · <span class="ref">Đứng {day["flat"]}</span> · '
                   f'<span class="dn">Giảm {day["down"]}</span> <span class="mut small">({n} mã có giá phiên {esc(cm.vn_date(day["asof"]))})</span>'
                   f'<div class="bar" aria-hidden="true"><span class="u" style="width:{100 * day["up"] / n:.1f}%"></span>'
                   f'<span class="f" style="width:{100 * day["flat"] / n:.1f}%"></span><span class="d" style="width:{100 * day["down"] / n:.1f}%"></span></div></div>')
    return f'<div class="cards">{"".join(out)}</div>' if out else ""


def _top(ctx: dict) -> str:
    c = ctx["context"]
    items = []
    fresh = c["asof"] == ctx["expected"]
    items.append(f'<span>Thị trường: <b>{esc(c["state"])}</b> <small class="mut">(EXPERIMENTAL)</small></span>')
    scan = c["market"].get("scan")
    if scan:
        items.append(f'<span>Quét: <b>{esc(SCAN_TEXT.get(scan["status"], scan["status"]))}</b>'
                     + (f' <small class="mut">({esc(scan["method"])})</small>' if scan.get("method") else "") + "</span>")
    items.append(f'<span>Giá: <b>{esc(cm.vn_date(c["asof"]))}</b> <span class="{"ok" if fresh else "no"}">'
                 f'{"mới" if fresh else "CŨ"}</span></span>')
    items.append(f'<span class="mut">Ảnh chụp phiên {esc(cm.vn_date(c["session"]))}, lần {esc(c["vintage"])}</span>')
    ses = ctx.get("session") or {}
    if ses.get("state") in ("OK", "SOON"):
        e = ses["expires_at"]
        items.append(f'<span>Phiên {esc(ses["source"].upper())}: tới {esc(e[11:16])} {esc(e[8:10])}/{esc(e[5:7])} '
                     f'<span class="{"no" if ses["state"] == "SOON" else "ok"}">(còn {esc(cm.num(ses["hours_left"], 1))} giờ)</span></span>')
    elif ses.get("state") == "UNKNOWN":
        items.append(f'<span class="mut">Phiên {esc(str(ses.get("source") or "").upper())}: không đọc được trạng thái phiên</span>')
    return f'<div class="top">{"".join(items)}</div>'


def _banners(ctx: dict) -> str:
    c, out, ses = ctx["context"], [], ctx.get("session") or {}
    if ses.get("state") == "EXPIRED":
        src = str(ses["source"])
        out.append(f'<div class="card banner bad" role="alert"><b>Phiên {esc(src.upper())} đã hết hạn.</b> Lần chạy tới sẽ không có giá mới. '
                   f'Mở phiên trong terminal của bạn: <code>vnstock auth {esc(src)}</code> (OTP chỉ gõ ở đó).</div>')
    elif ses.get("state") == "SOON":
        src = str(ses["source"])
        out.append(f'<div class="card banner">Phiên {esc(src.upper())} còn dưới {esc(cm.num(ctx.get("session_warn_hours") or 2, 0))} giờ. '
                   f'Mở phiên mới trước lần chạy tới: <code>vnstock auth {esc(src)}</code>.</div>')
    key = ctx.get("key") or {}
    if key.get("state") in ("SOON", "DUE"):
        src = str(key["source"])
        out.append(f'<div class="card banner{" bad" if key["state"] == "DUE" else ""}">Khóa API {esc(src.upper())} '
                   + (f"đã hết hạn ngày {esc(cm.vn_date(key['due_on']))}: không lấy được báo cáo tài chính mới. "
                      if key["state"] == "DUE" else f"còn {esc(key['days_left'])} ngày (hết hạn {esc(cm.vn_date(key['due_on']))}). ")
                   + f"Tạo khóa mới trên trang {esc(src.upper())} rồi lưu bằng <code>vnstock keys set {esc(src)}</code> trong terminal của bạn.</div>")
    for o in ctx.get("channels") or []:
        if o["on"] and o["blocked"]:
            out.append(f'<div class="card banner bad" role="alert"><b>Kênh {esc(o["title"])} đã bị ngắt</b> vì token hoặc cuộc trò chuyện không '
                       f'đúng: điện thoại không nhận được cảnh báo. Thiết lập lại: <code>ai-scanner alerts setup {esc(o["channel"])}</code>.</div>')
        elif o["on"] and o["unsent_high"]:
            out.append(f'<div class="card banner bad" role="alert"><b>{esc(o["unsent_high"])} cảnh báo quan trọng chưa gửi được qua '
                       f'{esc(o["title"])}.</b> Xem tại Hộp thư trên máy.</div>')
    mt = ctx.get("method")
    if mt and mt["state"] == "DECAY":
        out.append('<div class="card banner bad" role="alert"><b>Phương pháp lọc: SUY GIẢM.</b> Theo backtest tới phiên '
                   f'{esc(cm.vn_date(mt["data_to"]))}, cách chọn mã đang kém hơn mức trung bình của nhóm đủ điều kiện hoặc sụt giảm quá mức. '
                   'Công cụ không tự đổi tham số. <a href="/backtest">Xem Kiểm nghiệm</a>.</div>')
    here = url(ctx["group"], ctx.get("ticker"), ctx.get("sort"), ctx.get("desc"), ctx.get("exch"), ctx.get("sector"))
    for n in ctx.get("rebased") or []:
        out.append(f'<div class="card banner"><b>{esc(n["ticker"])}</b>: lịch sử giá được điều chỉnh ngày {esc(cm.vn_date(n["rebase_date"]))} '
                   f'(cổ tức, cổ phiếu thưởng hoặc tách cổ phiếu); giá vốn của bạn từ {esc(cm.vn_date(n["opened_on"]))} không tự điều chỉnh, '
                   "nên lãi/lỗ và khoảng cách tới cắt lỗ đang so giá đã điều chỉnh với giá vốn chưa điều chỉnh. Kiểm tra sự kiện và cập nhật cắt lỗ nếu cần."
                   + form("rebase_ack", ctx["token"], here, [], "Đã xem", hidden={"ticker": n["ticker"], "date": n["rebase_date"]}, secondary=True)
                   + "</div>")
    if c["asof"] is None or c["asof"] < ctx["expected"]:
        behind = ctx.get("behind")
        out.append(f'<div class="card banner bad" role="alert"><b>Giá chưa cập nhật.</b> Dữ liệu ngày {esc(cm.vn_date(c["asof"]))}'
                   + (f", chậm {esc(behind)} phiên" if behind else "") + f" so với phiên {esc(cm.vn_date(ctx['expected']))}. "
                   "Mọi con số và nhận xét dưới đây là của ngày dữ liệu đó. Chạy <code>ai-scanner refresh</code> rồi <code>ai-scanner run</code>.</div>")
    elif c["session"] < ctx["expected"]:
        out.append(f'<div class="card banner">Ảnh chụp lập cho phiên {esc(cm.vn_date(c["session"]))}; '
                   "chạy <code>ai-scanner run</code> để lập cho phiên mới.</div>")
    sc = c["market"].get("scan") or {}
    if sc.get("status") == "PARTIAL_RANKING":
        out.append(f'<div class="card banner"><b>Xếp hạng một phần (PARTIAL_RANKING).</b> Chỉ {esc(sc["covered"])}/{esc(sc["liquid"])} '
                   f'mã thanh khoản có giá phiên {esc(cm.vn_date(sc["asof"]))} ({esc(cm.pct(sc["coverage"], 0, False))}, cần '
                   f'{esc(cm.pct(sc["coverage_min"], 0, False))}). Điểm và phân vị tính trên phần còn lại; không lập kế hoạch mua.</div>')
    elif sc.get("status") == "OK" and sc.get("weak_market"):
        out.append(f'<div class="card banner"><b>Cảnh báo: thị trường yếu hoặc chưa rõ trạng thái ({esc(c["state"])}).</b> Kế hoạch mua vẫn được lập '
                   "để bạn tự cân nhắc; công cụ không chặn, vì backtest cho thấy việc đứng ngoài những phiên này không cải thiện lợi nhuận trung bình.</div>")
    elif sc.get("status") == "INSUFFICIENT_CROSS_SECTION":
        out.append(f'<div class="card banner">Chỉ {esc(sc["eligible"])} mã đủ điều kiện: chưa đủ để xếp hạng, '
                   "nên không có Ứng viên, Gần đạt hay kế hoạch mua.</div>")
    return "".join(out)


def _groups(ctx: dict) -> str:
    links = []
    for g, name in GROUPS:
        n = (len(ctx["context"]["market"].get("sectors", [])) if g == "sector"
             else len(ctx["results"]["rows"]) + len(ctx["results"]["pending"]) if g == "results" else ctx["counts"].get(g, 0))
        cls = " ".join(x for x in ("on" if g == ctx["group"] else "", "warn" if g == "holding_review" and n else "",
                                   "sub" if g in SUB else "") if x)
        if g in HEADERS:
            links.append(f'<div class="hd">{esc(HEADERS[g])}</div>')
        attr = f' class="{cls}"' if cls else ""
        links.append(f'<a href="{esc(url(g))}"{attr}><span>{esc(name)}</span><span>{n}</span></a>')
    search = (f'<form method="get" action="/board"><input type="hidden" name="g" value="{esc(ctx["group"])}">'
              f'<div class="row"><label>Mã<input name="t" maxlength="12" size="6"></label><button type="submit">Xem</button></div></form>')
    return f'<nav class="groups card">{"".join(links)}{search}</nav>'


def _sectors(ctx: dict) -> str:
    """`g=sector` without a sector: one row per ICB level-2 code; the names add up to the eligible count (A-F4-b)."""
    c = ctx["context"]
    secs, n_min = c["market"].get("sectors", []), ctx.get("sector_min_names")
    body = []
    for r in secs:
        state = ("" if r["status"] == "OK" else f"không đủ mã (cần {n_min})" if r["status"] == "TOO_FEW_NAMES"
                 else "chưa có mã ngành")
        body.append(f'<tr><td><a href="{esc(url("sector", i=r["icb"]))}">{esc(sector_name(r["icb"]))}</a></td>'
                    f'<td>{esc(r["icb"] if r["icb"] != "UNCLASSIFIED" else "—")}</td><td class="n">{r["names"]}</td>'
                    f'<td class="n">{esc(cm.pct(r["median_rs20"]) if r["median_rs20"] is not None else "—")}</td>'
                    f'<td class="mut">{esc(state)}</td></tr>')
    total = sum(r["names"] for r in secs)
    return (f'<h2>{esc(GROUP_NAMES["sector"])} ({len(secs)})</h2><p class="small mut">ICB cấp 2, chỉ mã đủ điều kiện xếp hạng RS20: '
            f'tổng {total} mã. RS20 trung vị so với VNINDEX, chỉ để quan sát; không chặn kế hoạch mua.</p>'
            '<div class="list"><table><thead><tr><th>Ngành</th><th>Mã ICB</th><th>Số mã</th><th>RS20 trung vị</th><th></th></tr>'
            f'</thead><tbody>{"".join(body) or "<tr><td colspan=5 class=mut>Chưa có mã đủ điều kiện.</td></tr>"}</tbody></table></div>')


def _results(ctx: dict) -> str:
    """`g=results`: what each buy plan returned by its time exit (spec v2 F9), per week and per plan."""
    rep = ctx["results"]
    weeks = "".join(f'<tr><td>{esc(w["week"])}</td><td class="n">{w["plans"]}</td><td class="n">{w["filled"]}</td>'
                    f'<td class="n">{w["not_filled"]}</td><td class="n">{w["unmeasured"]}</td>'
                    f'<td class="n">{esc(cm.pct(w["mean_ret_filled"]) if w["mean_ret_filled"] is not None else "—")}</td>'
                    f'<td class="n">{w["stop_hit_filled"]}</td></tr>' for w in rep["weeks"])
    plans = []
    for r in rep["pending"] + rep["rows"]:
        ret = r.get("ret_net")
        plans.append(f'<tr><td><a href="/plan?{esc(urlencode({"key": r["plan_key"]}))}">{esc(r["plan_key"])}</a></td>'
                     f'<td>{esc(RESULT_TEXT.get(r["status"], r["status"]))}</td><td>{esc(cm.vn_date(r["entry_session"]))}</td>'
                     f'<td class="n">{esc(cm.vnd(r["open_entry_vnd"]) if r.get("open_entry_vnd") else "—")}</td>'
                     f'<td>{esc(cm.vn_date(r["exit_session"]) if r.get("exit_session") else "—")}</td>'
                     f'<td class="n">{esc(cm.vnd(r["open_exit_vnd"]) if r.get("open_exit_vnd") else "—")}</td>'
                     f'<td class="n {"" if ret is None else "up" if ret > 0 else "dn" if ret < 0 else "ref"}">'
                     f'{esc(cm.pct(ret) if ret is not None else "—")}</td>'
                     f'<td>{esc(cm.vn_date(r["stop_hit_session"]) if r.get("stop_hit_session") else "—")}</td></tr>')
    return (f'<h2>{esc(GROUP_NAMES["results"])} ({len(plans)})</h2>'
            f'<div class="card banner"><b>{esc(SMALL_SAMPLE.capitalize())}.</b> Lãi/lỗ từ giá mở cửa phiên vào (t+1) tới giá mở cửa '
            "phiên thoát (t+11), sau phí và thuế ước tính (giá trị tạm), trên giá đã điều chỉnh. Kế hoạch bị bỏ qua vẫn được đo "
            "(nếu đã mua). Chạm cắt lỗ tính theo giá đóng cửa và không đổi kết quả.</div>"
            '<div class="list"><table><thead><tr><th>Tuần (phiên vào)</th><th>Kế hoạch</th><th>Khớp</th><th>Bỏ qua</th>'
            f'<th>Không đo</th><th>TB lãi/lỗ (khớp)</th><th>Chạm cắt lỗ</th></tr></thead><tbody>'
            f'{weeks or "<tr><td colspan=7 class=mut>Chưa có kế hoạch nào tới phiên thoát.</td></tr>"}</tbody></table></div>'
            '<h3>Từng kế hoạch</h3><div class="list"><table><thead><tr><th>Kế hoạch</th><th>Kết quả</th><th>Phiên vào</th>'
            '<th>Mở cửa vào</th><th>Phiên thoát</th><th>Mở cửa thoát</th><th>Lãi/lỗ sau phí</th><th>Chạm cắt lỗ</th></tr></thead>'
            f'<tbody>{"".join(plans) or "<tr><td colspan=8 class=mut>Chưa có kế hoạch mua.</td></tr>"}</tbody></table></div>')


def _list(ctx: dict) -> str:
    g, s, d, x, i = ctx["group"], ctx.get("sort") or "t", ctx.get("desc"), ctx.get("exch"), ctx.get("sector")
    if g == "results":
        return _results(ctx)
    if g == "sector" and not i:
        return _sectors(ctx)
    filt = [f'<a href="{esc(url(g, ctx.get("ticker"), s, d, None, i))}">{"<b>Mọi sàn</b>" if not x else "Mọi sàn"}</a>']
    filt += [f'<a href="{esc(url(g, ctx.get("ticker"), s, d, e, i))}">{f"<b>{e}</b>" if x == e else e}</a>' for e in EXCHANGES]
    head = []
    for k, label, _, sortable in COLUMNS:
        if sortable:
            nd = "desc" if (s == k and d != "desc") else None
            arrow = (" ▼" if d == "desc" else " ▲") if s == k else ""
            head.append(f'<th><a href="{esc(url(g, ctx.get("ticker"), k, nd, x, i))}">{esc(label)}{arrow}</a></th>')
        else:
            head.append(f"<th>{esc(label)}</th>")
    body = []
    for r in ctx["rows"]:
        m = r["metrics"]
        sel = ' class="sel"' if r["symbol"] == ctx.get("ticker") else ""
        cells = [f'<td><a href="{esc(url(g, r["symbol"], s, d, x, i, ctx.get("tab")))}"><b>{esc(r["symbol"])}</b></a></td>']
        for _, _, metric, _ in COLUMNS[1:-2]:                    # all but the ticker, the x/7 count and the comment
            klass = " ".join(x for x in ("" if metric == "exchange" else "n", _price_class(m) if metric in ("close", "chg_1d") else "") if x)
            cells.append(f'<td class="{klass}">{esc(_cell(m, metric))}</td>')
        cells.append(f'<td class="n">{esc(cm.met(r["criteria"]))}</td>')
        first = r["comments"][0]["text"] if r["comments"] else ""
        cells.append(f'<td class="cm" title="{esc(first)}">{esc(first)}</td>')
        body.append(f"<tr{sel}>{''.join(cells)}</tr>")
    if not body:
        body.append(f'<tr><td colspan="{len(COLUMNS)}" class="mut">Nhóm này không có mã nào.'
                    + (" Danh sách trống không nói gì về thị trường." if g in ("setup", "candidate") else "") + "</td></tr>")
    title = f"{GROUP_NAMES[g]} · {sector_name(i)}" if i else GROUP_NAMES[g]
    note = ""
    if g == "candidate":
        sc = ctx["context"]["market"].get("scan") or {}
        n = sc.get("no_statements")
        note = (f'<p class="small mut">Đạt C1 và C2. Kế hoạch mua chỉ lập cho {esc(sc.get("max_plans", "—"))} mã RS20 '
                "cao nhất, khi xếp hạng đủ độ phủ và giá mới. "
                + (f"{esc(n)} mã được xếp hạng chưa có báo cáo tài chính nên chưa kiểm được lỗ. " if n else "")
                + "Đây là quan sát, không phải khuyến nghị.</p>")
    elif g == "near":
        note = '<p class="small mut">Thiếu đúng một trong C1 và C2 (sát ngưỡng). Chỉ để quan sát, không lập kế hoạch.</p>'
    elif i:
        note = f'<p class="small"><a href="{esc(url("sector"))}">← Mọi ngành</a></p>'
    return (f'<h2>{esc(title)} ({len(ctx["rows"])})</h2>{note}<div class="filters small">{"".join(filt)}</div>'
            f'<div class="list"><table><thead><tr>{"".join(head)}</tr></thead><tbody>{"".join(body)}</tbody></table></div>')


def _side(ctx: dict) -> str:
    """Right column: the day's movers among liquid names and the sectors' median RS20 (observational)."""
    m = ctx["context"]["market"]
    mv, out = m.get("movers"), []
    if mv:
        def table(rows, value=False):
            body = "".join(f'<tr><td><a href="{esc(url(ctx["group"], r["symbol"]))}"><b>{esc(r["symbol"])}</b></a></td>'
                           f'<td class="n">{esc(cm.vnd(r["close"] * 1000))}</td><td class="n {_cls(r["chg_1d"])}">{esc(cm.pct(r["chg_1d"]))}</td>'
                           + (f'<td class="n">{esc(cm.bn(r["value_vnd"]) if r.get("value_vnd") else "—")}</td>' if value else "") + "</tr>"
                           for r in rows)
            return f'<table>{body or "<tr><td class=mut>Không có mã.</td></tr>"}</table>'
        out.append(f'<div class="card"><h3>Biến động phiên {esc(cm.vn_date(ctx["context"]["asof"]))}</h3>'
                   f'<p class="small mut">Chỉ {mv["liquid"]} mã thanh khoản (GTGD20 từ 10 tỷ). Quan sát, không phải tín hiệu.</p>'
                   f'<details open><summary>Tăng mạnh</summary>{table(mv["up"])}</details>'
                   f'<details><summary>Giảm mạnh</summary>{table(mv["down"])}</details>'
                   f'<details><summary>Giá trị giao dịch</summary>{table(mv["value"], True)}</details></div>')
    secs = [r for r in m.get("sectors", []) if r["median_rs20"] is not None]
    if secs:
        top = max(abs(r["median_rs20"]) for r in secs) or 1
        bars = []
        for r in secs:
            v = r["median_rs20"]
            w = 50 * abs(v) / top
            pos = f"left:50%;width:{w:.1f}%;background:var(--up)" if v >= 0 else f"left:{50 - w:.1f}%;width:{w:.1f}%;background:var(--down)"
            bars.append(f'<div class="sbar"><a href="{esc(url("sector", i=r["icb"]))}" title="{esc(sector_name(r["icb"]))}">'
                        f'{esc(sector_name(r["icb"]))}</a><div class="track" aria-hidden="true"><span class="zero"></span>'
                        f'<span style="{pos}"></span></div><span class="n {_cls(v)}">{esc(cm.pct(v))}</span></div>')
        out.append(f'<div class="card"><h3>Ngành: RS20 trung vị</h3><p class="small mut">So với VNINDEX, ngành có từ '
                   f'{esc(ctx.get("sector_min_names"))} mã đủ điều kiện.</p>{"".join(bars)}</div>')
    return f'<aside class="side">{"".join(out)}</aside>'


def _kv(pairs) -> str:
    """Label / value cells; `cls` is one of this module's colour classes, never data."""
    cells = []
    for label, value, cls in pairs:
        attr = f' class="{cls}"' if cls else ""
        cells.append(f"<div><span>{esc(label)}</span><span{attr}>{esc(value)}</span></div>")
    return f'<div class="kv">{"".join(cells)}</div>'


def _quote(m: dict) -> str:
    """Price header of the selected stock: last close, change, reference, next session's limits, day range, volume,
    value and the 52-week range. Thousand-VND bars are shown in VND."""
    if m.get("close") is None:
        return ""
    k = 1000
    chg_abs = (m["close"] - m["prev_close"]) * k if m.get("prev_close") else None
    head = (f'<div class="quote"><span class="px {_price_class(m)}">{esc(cm.vnd(m["close"] * k))}</span>'
            f'<span class="{_price_class(m)}">{esc(("+" if chg_abs > 0 else "") + cm.vnd(chg_abs) + " " if chg_abs is not None else "")}'
            f'{esc(cm.pct(m["chg_1d"]) if m.get("chg_1d") is not None else "")}</span>'
            f'<span class="mut small">ngày {esc(cm.vn_date(m.get("d")))}</span></div>')

    def px(x):
        return cm.vnd(x * k) if x is not None else "—"
    return head + _kv([
        ("Tham chiếu", px(m.get("prev_close")), "ref"), ("Trần phiên tới", cm.vnd(m["ceiling_vnd"]) if m.get("ceiling_vnd") else "—", "ce"),
        ("Sàn phiên tới", cm.vnd(m["floor_vnd"]) if m.get("floor_vnd") else "—", "fl"), ("Mở cửa", px(m.get("open")), ""),
        ("Cao", px(m.get("high")), ""), ("Thấp", px(m.get("low")), ""),
        ("Khối lượng", cm.vnd(m["volume"]) if m.get("volume") is not None else "—", ""),
        ("Giá trị", cm.bn(m["value_vnd"]) if m.get("value_vnd") else "—", ""),
        ("Cao 52 tuần", px(m.get("hi_52w")), ""), ("Thấp 52 tuần", px(m.get("lo_52w")), "")])


def _overview(row: dict, fin: dict | None = None) -> str:
    m = row["metrics"]
    val = []
    if fin:
        by = {x["id"]: x for x in fin["metrics"]}
        val = [(f'{by[k]["label"]} ({fu.label(fin["period"])})' if k == "M14" else by[k]["label"], fu.fmt(by[k]), "")
               for k in ("M15", "M17", "M14", "M06")]

    def pct(key, sign=True):
        return cm.pct(m[key], sign=sign) if m.get(key) is not None else "—"
    pos = None
    if m.get("hi_52w") and m.get("lo_52w") and m["hi_52w"] > m["lo_52w"] and m.get("close") is not None:
        pos = (m["close"] - m["lo_52w"]) / (m["hi_52w"] - m["lo_52w"])
    return (_kv([("RS20 so VNINDEX", pct("rs20"), _cls(m.get("rs20"))), ("Phân vị RS20", cm.num(m["rs20_pct"], 0) if m.get("rs20_pct") is not None else "—", ""),
                 ("Lợi suất 5 phiên", pct("ret_5"), _cls(m.get("ret_5"))), ("Lợi suất 20 phiên", pct("ret_20"), _cls(m.get("ret_20"))),
                 ("Lợi suất 60 phiên", pct("ret_60"), _cls(m.get("ret_60"))), ("So SMA20", pct("dist_sma_20"), _cls(m.get("dist_sma_20"))),
                 ("So SMA50", pct("dist_sma_50"), _cls(m.get("dist_sma_50"))), ("So SMA200", pct("dist_sma_200"), _cls(m.get("dist_sma_200"))),
                 ("ATR14", pct("atr14_pct", False), ""), ("RSI14", cm.num(m["rsi14"], 1) if m.get("rsi14") is not None else "—", ""),
                 ("KL so trung vị 20", cm.num(m["vol_ratio"], 2) + "×" if m.get("vol_ratio") is not None else "—", ""),
                 ("GTGD20 trung vị", cm.bn(m["turnover20_vnd"]) if m.get("turnover20_vnd") else "—", ""),
                 ("Vị trí trong biên 52 tuần", cm.pct(pos, 0, False) if pos is not None else "—", ""),
                 ("Số phiên có giá", str(m.get("sessions") or 0), "")] + val)
            + '<p class="small mut">Số liệu kỹ thuật của ngày dữ liệu, giá đã điều chỉnh. Chỉ RS20 được dùng để xếp hạng.</p>')


def _commentary(row: dict) -> str:
    blocks = []
    for b, title in cm.BLOCKS:
        lines = [x["text"] for x in row["comments"] if x["block"] == b]
        if lines:
            blocks.append(f'<div class="blk"><h3>{esc(title)}</h3><ul>{"".join(f"<li>{esc(x)}</li>" for x in lines)}</ul></div>')
    crit = "".join(f'<tr><td>{esc(x["id"])}</td><td class="{"ok" if x["ok"] is True else "no" if x["ok"] is False else "mut"}">'
                   f'{"ĐẠT" if x["ok"] is True else "KHÔNG" if x["ok"] is False else "chưa xác định"}</td><td>{esc(x["label"])}</td></tr>'
                   for x in row["criteria"])
    return (f'<div class="cols"><div class="card">{"".join(blocks) or "<p class=mut>Không có nhận xét.</p>"}</div>'
            f'<div class="card"><h3>Bảng {len(row["criteria"])} tiêu chí: {esc(cm.met(row["criteria"]))} '
            f'<small class="mut">(mô tả, không phải điểm xếp hạng)</small></h3><table>{crit}</table></div></div>')


def fin_bars(qs: list[dict], w: int = 560, h: int = 180) -> str:
    """Revenue and parent profit of the last quarters as server-drawn bars (inline SVG); the table below prints the numbers.
    A missing value draws no bar (never a zero bar)."""
    vals = [x for q in qs for x in (q["revenue"], q["profit"]) if x is not None]
    if not qs or not vals:
        return ""
    hi, lo = max(max(vals), 0), min(min(vals), 0)
    span = (hi - lo) or 1
    top, bottom = 8, h - 22
    zero = top + (hi / span) * (bottom - top)
    slot = (w - 10) / len(qs)
    bw = slot * 0.32
    parts = [f'<line x1="5" x2="{w - 5}" y1="{zero:.1f}" y2="{zero:.1f}" stroke="var(--line)"/>']
    for i, q in enumerate(qs):
        x0 = 5 + i * slot + slot * 0.15
        for j, (v, color) in enumerate(((q["revenue"], "var(--brand)"), (q["profit"], "var(--up)" if (q["profit"] or 0) >= 0 else "var(--down)"))):
            if v is None:
                continue
            y = top + ((hi - max(v, 0)) / span) * (bottom - top)
            hh = abs(v) / span * (bottom - top)
            parts.append(f'<rect x="{x0 + j * (bw + 2):.1f}" y="{y:.1f}" width="{bw:.1f}" height="{max(hh, 1):.1f}" fill="{color}"/>')
        parts.append(f'<text x="{x0 + bw:.1f}" y="{h - 6}" fill="var(--mut)" font-size="11" text-anchor="middle">{esc(fu.label(q["period"]))}</text>')
    return (f'<svg width="{w}" height="{h}" viewBox="0 0 {w} {h}" style="max-width:100%;height:auto" role="img" aria-label="Doanh thu và LN cổ đông mẹ {len(qs)} quý">'
            f'{"".join(parts)}</svg>')


def _financials(ctx: dict) -> str:
    """The "Tài chính" tab (spec v3 S11c): latest quarter and when it was read, 8 quarters, M01-M21 with reasons."""
    f = ctx.get("fin")
    if not f:
        how = ("Chạy <code>ai-scanner fundamentals</code>." if ctx.get("fin_source") else
               "Đặt <code>fundamentals.source: fhsc</code> trong file cấu hình, lưu khóa bằng <code>vnstock keys set fhsc</code> "
               "trong terminal của bạn, rồi chạy <code>ai-scanner fundamentals</code>.")
        return f'<div class="card mut">Chưa có báo cáo tài chính cho mã này. {how}</div>'
    fs, period, got = f["fs"], f["period"], f["retrieved"]
    head = (f'<p><b>Kỳ {esc(fu.label(period))}</b>, lấy ngày {esc(cm.vn_date(got))} · nguồn {esc(str(f["source"] or "").upper())}'
            + (f' · <span class="mut">mẫu báo cáo {esc(fs.company_type)}</span>' if fs.company_type and fs.company_type != "regular" else "")
            + "</p>")
    notes = "".join(f"<li>{esc(n['text'])}</li>" for n in f["notes"])
    failed = "".join(f'<li class="no">Lần lấy gần nhất của báo cáo {esc(fu.STATEMENT_NAMES.get(st, st))} không thành công ({esc(code)}); '
                     "số dưới đây là của lần lấy trước.</li>" for st, code in fs.failed.items())
    qs = f["quarters"]
    qrows = "".join(f'<tr><td>{esc(fu.label(q["period"]))}</td><td class="n">{esc(cm.bn(q["revenue"]) if q["revenue"] is not None else "—")}</td>'
                    f'<td class="n {_cls(q["profit"])}">{esc((cm.bn(q["profit"]) if q["profit"] >= 0 else "-" + cm.bn(-q["profit"])) if q["profit"] is not None else "—")}</td></tr>'
                    for q in reversed(qs))
    rev = "Tổng thu nhập hoạt động" if fs.company_type == "bank" else "Doanh thu thuần"
    mrows = "".join(f'<tr><td>{esc(m["id"])}</td><td>{esc(m["label"])}</td><td class="n{" mut" if m["value"] is None else ""}">{esc(fu.fmt(m))}</td>'
                    f'<td class="small mut">{esc(fu.label(m["period"]) if m["period"] and "-Q" in m["period"] else m["period"] or "")}</td>'
                    f'<td class="small mut">{esc("; ".join(fu.FLAG_TEXT.get(x, x) for x in m["flags"]) if m["value"] is not None else "")}</td></tr>'
                    for m in f["metrics"])
    return (f'<div class="card">{head}<ul>{notes}{failed}</ul>{fin_bars(qs)}'
            f'<p class="small mut"><span class="up">■</span> LN cổ đông mẹ · <span style="color:var(--brand)">■</span> {esc(rev)} (VND)</p>'
            f'<table><tr><th>Kỳ</th><th>{esc(rev)}</th><th>LN cổ đông mẹ</th></tr>{qrows}</table></div>'
            f'<div class="card"><table><tr><th></th><th>Chỉ số</th><th>Giá trị</th><th>Kỳ</th><th>Ghi chú</th></tr>{mrows}</table>'
            '<p class="small mut">P/E và P/B chỉ tính tại ngày giá gần nhất. Số thiếu hiện "—" kèm lý do, không bao giờ là 0. '
            "Bộ lọc chỉ dùng lợi nhuận 4 quý, vốn chủ, định giá và 7 tín hiệu chất lượng, tính từ ngày số liệu được coi là công khai; các chỉ số còn lại để tham khảo. Dữ liệu của nguồn chỉ dùng cho chủ khóa, không phân phối lại.</p></div>")


def _detail(ctx: dict) -> str:
    t, row = ctx.get("ticker"), ctx.get("row")
    if not t:
        return '<p class="mut">Chọn một mã trong danh sách để xem biểu đồ và nhận xét.</p>'
    if row is None:
        return (f'<div class="card">Mã {esc(t)} không có trong ảnh chụp: chỉ cổ phiếu thường đang giao dịch trên HOSE, HNX, UPCoM, '
                "mã đang nắm và mã có kế hoạch mua được phân tích.</div>")
    m = row["metrics"]
    tab = ctx.get("tab") if ctx.get("tab") in dict(TABS) else DEFAULT_TAB
    args = (ctx["group"], t, ctx.get("sort"), ctx.get("desc"), ctx.get("exch"), ctx.get("sector"))
    here = url(*args, tab=tab)
    head = (f'<h2>{esc(t)} <small class="mut">{esc(m.get("exchange") or "")} · {esc(m.get("name") or "")} · '
            f'{esc(sector_name(m.get("icb")))}</small></h2>{_quote(m)}')
    watched = t in ctx.get("watch", set())
    acts = [form("watch_remove" if watched else "watch_add", ctx["token"], here, [], "Bỏ theo dõi" if watched else "+ Theo dõi",
                 hidden={"ticker": t}, secondary=True)]
    if ctx.get("plan_key"):
        acts.append(f'<a href="/plan?{esc(urlencode({"key": ctx["plan_key"]}))}">Mở kế hoạch mua</a>')
    acts.append('<a href="/holdings">Ghi giao dịch</a>')
    tools = "".join(f'<button type="button" class="sec" data-range="{k}">{esc(lbl)}</button>' for k, lbl in RANGES)
    tools += '<span class="sep"></span><button type="button" class="sec" data-tf="D">Ngày</button><button type="button" class="sec" data-tf="W">Tuần</button>'
    tools += '<span class="sep"></span>' + "".join(f'<button type="button" class="sec" data-sma="{p}">SMA{p}</button>' for p in (20, 50, 200))
    tools += '<span class="sep"></span><button type="button" class="sec" data-pane="rsi">RSI14</button><button type="button" class="sec" data-pane="macd">MACD</button>'
    chart = (f'<div class="tools">{tools}</div><div id="legend" aria-live="off"></div><div id="chart" data-t="{esc(t)}"></div>'
             f'<p class="small mut">SMA20 cam · SMA50 xanh · SMA200 tím · đường đứt: giá vào, cắt lỗ, giá vốn, trần/sàn phiên tới. '
             f'<span id="chart-notes"></span></p>')
    tabs = "".join(f'<a href="{esc(url(*args, tab=k))}"{" class=on" if k == tab else ""}>{esc(lbl)}</a>' for k, lbl in TABS)
    body = _commentary(row) if tab == "cm" else _overview(row, ctx.get("fin")) if tab == "ov" else _financials(ctx)
    return f'{head}<div class="tools">{"".join(acts)}</div>{chart}<div class="tabs">{tabs}</div>{body}'


def page(ctx: dict) -> str:
    """The board's body. ctx: context (latest snapshot or None), counts, group, rows, sort, desc, exch, sector, ticker, row,
    tab, expected (session date), behind, watch (set), token, plan_key, sector_min_names, session, key, rebased."""
    if ctx["context"] is None:
        return ('<div class="card banner">Chưa có ảnh chụp thị trường. Chạy <code>ai-scanner refresh</code> rồi '
                '<code>ai-scanner run</code> để lập bảng.</div>')
    return (_top(ctx) + _cards(ctx) + _banners(ctx) + f'<div class="grid">{_groups(ctx)}<section>{_list(ctx)}{_detail(ctx)}</section>'
            f'{_side(ctx)}</div><p class="small mut">{esc(cm.DISCLAIMER)} {esc(ATTRIBUTION)}</p>')
