"""HTML of the watch desk `/board` (spec v2 F1, v7 F22) and of the page `/signals`. Vietnamese (D6).

The desk answers three questions side by side: which name deserves a look (left: the group's names, by size), what its price
does (centre: the chart), what is known about the company (right: ui/panel.py). From 1,200 px it fills the screen and each
pane scrolls on its own. `/signals` is the same group as a sortable table with every column.
Everything is addressed by the URL (`?g=&t=&s=&d=&x=&i=&z=&tab=`), no cookie; `g=sector` lists the ICB level-2 sectors and `i`
picks one, `z` is the size. The only script is /static/board.js (chart from /api/bars, keys); without it everything but the
chart and the keys works. Every dynamic value goes through `esc`. Colours follow the Vietnamese convention and are never the
only signal (signs and words are always printed). "x/7" and the comment column cannot be sorted: they describe, they do not rank.
"""
from __future__ import annotations

from urllib.parse import urlencode

from ai_stock_scanner.analysis import commentary as cm
from ai_stock_scanner.analysis.features import SIZES, size_of
from ai_stock_scanner.analysis.market import sector_name
from ai_stock_scanner.analysis.signals import LEVELS, SIGNALS
from ai_stock_scanner.plans.results import SMALL_SAMPLE
from ai_stock_scanner.ui.market import sector_table, world
from ai_stock_scanner.ui.panel import panel, signal_tag
from ai_stock_scanner.ui.views import backup_line, board_url, chg_class, esc, form, price_class, rebase_notices

GROUPS = (("holding_review", "Vị thế cần xem"), ("signal", "Tín hiệu hôm nay"), ("holding", "Vị thế đang nắm"), ("setup", "Thiết lập mua phiên tới"),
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
           ("v", "GTGD20", "turnover20_vnd", True), ("g", "Tín hiệu", "signals", False), ("k", "x/7", None, False), ("m", "Nhận xét", None, False))
SORT_KEY = {k: m for k, _, m, ok in COLUMNS if ok}
LEVEL_HELP = {"L": "Hiện mọi tín hiệu", "V": "Tín hiệu tăng phải có khối lượng từ 1,5 lần trung bình 20 phiên",
              "C": "Như Vừa, và EMA10 phải trên EMA20"}
# key, tooltip, path of its 18 x 18 icon; the drawings are kept in this browser only (static/board.js)
DRAWING = (("c", "Con trỏ (Esc)", "M9 2v14M2 9h14"), ("t", "Đường xu hướng: bấm hai điểm", "M3 15L15 3M3 15h.01M15 3h.01"),
           ("r", "Tia, kéo dài sang phải: bấm hai điểm", "M3 15L15 3M9 3h6v6"), ("h", "Đường ngang: bấm một điểm", "M1 9h16M9 7.500v3"),
           ("v", "Đường dọc: bấm một điểm", "M9 1v16M7.500 9h3"), ("x", "Xóa một hình: bấm vào hình", "M7 15h9M3 11l7-7 5 5-6 6H6z"),
           ("all", "Xóa mọi hình vẽ của mã này", "M3 5h12M7 5V3h4v2M5 5l1 11h6l1-11"))
RANGES = (("3M", "3T"), ("6M", "6T"), ("1Y", "1N"), ("3Y", "3N"), ("ALL", "Tất cả"))
ATTRIBUTION = "Biểu đồ: TradingView Lightweight Charts™, Copyright (c) 2026 TradingView, Inc. (Apache-2.0)."

COMMON_CSS = """
.sizes{display:grid;grid-template-columns:repeat(4,1fr);gap:.45rem;margin-bottom:.5rem}.sizes a{text-align:center;padding:.45rem .1rem;border-radius:6px;text-decoration:none;color:var(--fg);font-weight:600;background:var(--surface);border:1px solid var(--line)}
.sizes small{display:block;font-weight:400;color:var(--mut)}.sizes a.on,.sizes a.on small{background:var(--brand);color:var(--on-brand)}.sizes a:hover:not(.on){background:var(--hover)}
.groups{margin:0}.groups>summary{list-style:none;display:flex;gap:.5rem;padding:.35rem .2rem;color:var(--mut)}.groups>summary::-webkit-details-marker{display:none}
.groups>summary::before{content:"▸"}.groups[open]>summary::before{content:"▾"}.groups>summary span{margin-left:auto}.groups>summary:hover{color:var(--fg)}
.groups nav{border:1px solid var(--line);border-radius:8px;background:var(--surface);padding:.3rem;margin-bottom:.4rem}
.groups a{display:flex;justify-content:space-between;padding:.2rem .55rem;border-radius:4px;text-decoration:none;color:var(--fg)}
.groups a.on{background:var(--brand);color:var(--on-brand)}.groups a:hover:not(.on){background:var(--hover)}.groups .warn{color:var(--down);font-weight:600}
.groups a.on.warn{color:var(--on-brand)}.groups a.sub{padding-left:1.3rem}.groups .hd{padding:.35rem .55rem .1rem;font-weight:600;color:var(--mut)}
.list tr.sel td{background:var(--sel)}.list{overflow:auto;border:1px solid var(--line);border-radius:6px}
.list table{border:0}.list th{position:sticky;top:0;z-index:1}.list th a{color:inherit;text-decoration:none}
td.cm{max-width:28rem;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.strip{display:flex;flex-wrap:wrap;gap:.1rem 1.6rem;padding:.4rem 1rem;font-size:.82rem;color:var(--mut);border-top:1px solid var(--line);align-items:center}
.strip b{color:var(--fg);font-weight:600}.strip .end{margin-left:auto}.strip .menu>div{top:auto;bottom:calc(100% + .5rem);width:min(34rem,90vw);padding:.6rem .8rem}
.strip .menu p{margin:.2rem 0}.filters a{margin-right:.5rem}
.alerts{display:flex;flex-wrap:wrap;align-items:center}.alerts>.card{flex:1 1 100%;margin:0;border:0;border-left:3px solid var(--down);border-radius:0;padding:.25rem 1rem;font-size:.84rem}
.alerts>details{flex:1 1 100%;padding:.15rem 1rem}.alerts form{display:inline-block;margin:0 .4rem}
"""
TABLE_CSS = COMMON_CSS + "main{max-width:none;margin:0;padding:0 0 .5rem}main>*:not(.alerts):not(.strip){margin-left:1rem;margin-right:1rem}.groups{max-width:26rem}.sizes{max-width:30rem;margin-top:.6rem}"
CSS = COMMON_CSS + """main.board{max-width:none;margin:0;padding:0}
main.board>h1{position:absolute;width:1px;height:1px;overflow:hidden;clip-path:inset(50%)}
.desk{display:grid;grid-template-columns:clamp(18.5rem,20vw,24rem) minmax(0,1fr) clamp(22rem,19.5vw,24rem);border-top:1px solid var(--line)}
.desk.wide{grid-template-columns:clamp(18.5rem,20vw,24rem) minmax(0,1fr) 2.6rem}.desk.wide .right>*:not(.tabs),.desk.wide .tabs a{display:none}
.pane{min-width:0}#chart-notes:empty{display:none}.mid{overflow:auto}.mid>h2,.mid>h3,.mid>p,.mid>.list,.mid>.card{margin:.7rem 1rem}.left{padding:.8rem 0 0 .8rem;border-right:1px solid var(--line)}.right{padding:0 .8rem .8rem;border-left:1px solid var(--line)}
.left .sizes,.left .groups{margin-right:.8rem}
@media (min-width:1200px){body{height:100vh;display:flex;flex-direction:column}main.board{flex:1;min-height:0;display:flex;flex-direction:column}
.desk{flex:1;min-height:26rem}.pane{min-height:0}.right{overflow:auto}.left,.mid{display:flex;flex-direction:column}.names{flex:1;min-height:8rem;overflow:hidden auto}.plot{flex:1}}
.names table{background:none}.names td{padding:.65rem .5rem;border-color:var(--line);font-size:.95rem}.names tr{position:relative}.names tr.sel td{background:var(--sel)}
.names tr.sel td:first-child{box-shadow:inset 3px 0 var(--brand)}.names td:first-child{padding-left:.9rem}.names td:last-child{padding-right:1rem}
.names a{text-decoration:none;color:var(--fg)}.names a::after{content:"";position:absolute;inset:0}.names a::before{content:"■";font-size:.6rem;color:var(--mut);display:inline-block;width:1.4rem;vertical-align:.1rem}
.names a.up::before{content:"▲";color:var(--up)}.names a.dn::before{content:"▼";color:var(--down)}.names .sig{margin:.3rem 0 0 1.4rem}
.names,.right,.groups nav{scrollbar-width:thin;scrollbar-color:var(--line) transparent}
.quote{display:flex;gap:.8rem;align-items:center;padding:.55rem 1rem;border-bottom:1px solid var(--line);white-space:nowrap}.quote h2{font-size:1.45rem;margin:0}
.quote .px{font-size:1.45rem;font-weight:600;font-variant-numeric:tabular-nums}.quote .co{flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis}.quote .chg{font-size:1.02rem}
.quote form{margin:0}.quote button,.quote>a{padding:.2rem .6rem;font-size:.84rem;border-color:var(--line)}.quote>a{border:1px solid var(--line);border-radius:4px;text-decoration:none}
.lv{display:flex;background:var(--surface);border-radius:6px;padding:.15rem}.quote .lv button{border:0;color:var(--mut);font-weight:600;padding:.25rem .7rem}.quote .lv button[aria-pressed=true]{background:#2A2F3B;color:var(--fg)}
.opts{display:grid;gap:.5rem;width:20rem;padding:.3rem;white-space:normal}.opts div{display:flex;flex-wrap:wrap;gap:.3rem;align-items:center}.opts div>span{flex:0 0 100%;font-size:.78rem;color:var(--mut)}
.plot{display:grid;grid-template-columns:3.2rem minmax(0,1fr);min-height:20rem}.draw{border-right:1px solid var(--line);display:flex;flex-direction:column;align-items:center;gap:.35rem;padding:.6rem 0}
.draw button{width:2.3rem;height:2.3rem;padding:0;display:grid;place-items:center;background:none;border:0;color:var(--mut);border-radius:6px}.draw button:hover{background:var(--hover);color:var(--fg)}
.draw button[aria-pressed=true]{background:var(--hover);color:var(--brand)}.draw button[data-draw=x]{border-top:1px solid var(--line);border-radius:0;margin-top:.3rem;padding-top:.3rem}
.canvas{position:relative;min-width:0}#chart{position:absolute;inset:0}
#legend{position:absolute;z-index:3;left:.9rem;top:.6rem;pointer-events:none;font-size:.84rem;font-variant-numeric:tabular-nums;color:var(--mut);line-height:1.7}#legend span{margin-right:1.1rem}#legend i{display:inline-block;width:.9rem;height:2px;vertical-align:.28rem;margin-right:.4rem}
.kv{display:grid;grid-template-columns:minmax(0,1fr);gap:.1rem 1rem;margin:.3rem 0;font-size:.88rem}
.kv div{display:flex;justify-content:space-between;gap:.5rem;border-bottom:1px solid var(--line);padding:.2rem 0}
.kv div span:first-child{color:var(--mut)}.kv div span:last-child{font-variant-numeric:tabular-nums;text-align:right}
.tabs{display:flex;gap:.9rem;border-bottom:1px solid var(--line);margin:0 -.8rem .8rem;padding:0 .8rem;position:sticky;top:0;background:var(--bg);z-index:2}
.tabs a{padding:.95rem 0 .75rem;text-decoration:none;color:var(--mut);border-bottom:2px solid transparent;font-size:.88rem;font-weight:600;white-space:nowrap}.tabs a.on{color:var(--fg);border-bottom-color:var(--fg)}
.tabs button{margin-left:auto;background:none;border:0;color:var(--mut);padding:.2rem;font-size:1rem}
.right .card{padding:.4rem .7rem;margin:.6rem 0;border:0;border-radius:8px;overflow-x:auto}.right table{font-size:.84rem;background:none}.right th,.right td{padding:.25rem .3rem}
.box{background:var(--surface);border-radius:8px;padding:.75rem .95rem;margin:0 0 .75rem}.box h3{margin:0 0 .35rem;font-size:.95rem}.box p{margin:.2rem 0}
.box.up{background:var(--good-bg);color:var(--fg)}.box.dn{background:var(--bad-bg);color:var(--fg)}.box.ref{background:var(--warn-bg);color:var(--fg)}
.box.up h3{color:var(--up)}.box.dn h3{color:var(--down)}.box.ref h3{color:var(--ref)}.box ul{margin:0;padding-left:1.1rem}.box li{margin:.45rem 0}.box.up li::marker{color:var(--up)}.box.dn li::marker{color:var(--down)}.box.ref li::marker{color:var(--ref)}
.pair{display:flex;justify-content:space-between;color:var(--mut)}.big{display:flex;gap:1rem;align-items:center;margin:.3rem 0 .6rem}.score{font-size:2.9rem;line-height:1.1;font-weight:700;font-variant-numeric:tabular-nums}
.badge{display:inline-block;border-radius:5px;padding:.15rem .7rem;font-weight:600;background:var(--hover)}.badge.up{background:var(--good-bg)}.badge.dn{background:var(--bad-bg)}.badge.ref{background:var(--warn-bg)}
.seg{display:grid;grid-template-columns:repeat(10,1fr);gap:4px;margin-bottom:.6rem}.seg i{height:7px;border-radius:2px;background:var(--line);overflow:hidden}.seg i span{display:block;height:100%;background:currentColor}
.box details{border-top:1px solid var(--line);padding-top:.5rem}.box summary{font-weight:600}
.tiles{display:grid;grid-template-columns:repeat(3,1fr);gap:.45rem;margin-bottom:.75rem}.tiles .box{margin:0;padding:.6rem .7rem;font-size:.84rem;color:var(--mut)}.tiles b{display:block;font-size:1rem;color:var(--fg)}.tiles .up b{color:var(--up)}.tiles .dn b{color:var(--down)}
.blk h3{font-size:.92rem;margin:.5rem 0 .1rem}.blk ul{margin:.1rem 0;padding-left:1.1rem;font-size:.88rem}
@media (max-width:1599px){.strip .end{display:none}.strip .menu{margin-left:auto}.tabs{gap:.6rem}.tabs a{font-size:.82rem}.names td{padding-left:.2rem;padding-right:.2rem;font-size:.88rem}
.names td:last-child{padding-right:.8rem}.names a::before{width:1.1rem}.names .sig{margin-left:1.1rem}.quote{gap:.6rem}}
@media (max-width:1199px){.desk{grid-template-columns:17rem minmax(0,1fr)}.right{grid-column:1 / -1}.quote{flex-wrap:wrap}.names{max-height:70vh;overflow:auto}.plot{height:460px}}
@media (max-width:799px){.desk{grid-template-columns:minmax(0,1fr)}.names{max-height:40vh}.quote .co{display:none}}
"""


def default_group(counts: dict) -> str:
    for g, _ in GROUPS:
        if counts.get(g):
            return g
    return "all"


def today_signal(m: dict) -> dict | None:
    """The signal at the name's newest close, or None. The group "signal" also asks that this close is the newest session."""
    last = (m.get("signals") or [None])[-1]                                    # absent in snapshots before spec v7
    return last if last and last["d"] == m.get("d") else None


def _cell(m: dict, metric: str) -> str:
    v = m.get(metric)
    if metric == "signals":
        return SIGNALS[v[-1]["code"]].name if today_signal(m) else ""
    if v is None:
        return "—"
    if metric == "close":
        return cm.num(v, 2)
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


def _strip(ctx: dict) -> str:
    """The bottom line: how old the data is, the surroundings, the source session; the rest and the disclaimer open on request."""
    c = ctx["context"]
    fresh = c["asof"] == ctx["expected"]
    items = [f'<span>● Số chốt phiên <b>{esc(cm.vn_date(c["asof"])[:5])}</b> <span class="{"ok" if fresh else "no"}">{"mới" if fresh else "CŨ"}</span></span>']
    items += [f'<span>{esc(name)}{f" {esc(d)}" if d else ""} <b class="{cls}">{esc(value)}</b></span>' for name, value, d, cls in world(c)]
    ses = ctx.get("session") or {}
    if ses.get("state") in ("OK", "SOON"):
        e = ses["expires_at"]
        items.append(f'<span>Phiên {esc(ses["source"].upper())} tới {esc(e[11:16])} {esc(e[8:10])}/{esc(e[5:7])} '
                     f'<span class="{"no" if ses["state"] == "SOON" else "ok"}">(còn {esc(cm.num(ses["hours_left"], 1))} giờ)</span></span>')
    elif ses.get("state") == "UNKNOWN":
        items.append(f'<span>Phiên {esc(str(ses.get("source") or "").upper())}: không đọc được trạng thái phiên</span>')
    scan = c["market"].get("scan")
    more = [f'Ảnh chụp phiên {esc(cm.vn_date(c["session"]))}, lần {esc(c["vintage"])}.'
            + (f' Quét: {esc(SCAN_TEXT.get(scan["status"], scan["status"]))}' + (f' ({esc(scan["method"])})' if scan.get("method") else "") + "." if scan else ""),
            "Giá ở Bàn theo dõi, Tín hiệu và Thị trường: nghìn đồng. Kế hoạch mua và sổ giao dịch: đồng.", esc(cm.DISCLAIMER), esc(ATTRIBUTION)]
    items.append('<span class="end">Phím 1, 2, 3 đổi trang, ↑↓ đổi mã</span><details class="menu"><summary>Chỉ để phân tích</summary><div>'
                 + "".join(f"<p>{x}</p>" for x in more) + "</div></details>")
    return f'<div class="strip">{"".join(items)}</div>'


def _banners(ctx: dict) -> tuple[list[str], list[str]]:
    """(red, ordinary): the red ones are always shown, the others fold into one line."""
    c, red, out, ses = ctx["context"], [], [], ctx.get("session") or {}
    if ses.get("state") == "EXPIRED":
        src = str(ses["source"])
        red.append(f'<div class="card banner bad" role="alert"><b>Phiên {esc(src.upper())} đã hết hạn.</b> Lần chạy tới sẽ không có giá mới. '
                   f'Mở phiên trong terminal của bạn: <code>vnstock auth {esc(src)}</code> (OTP chỉ gõ ở đó).</div>')
    elif ses.get("state") == "SOON":
        src = str(ses["source"])
        out.append(f'<div class="card banner">Phiên {esc(src.upper())} còn dưới {esc(cm.num(ctx.get("session_warn_hours") or 2, 0))} giờ. '
                   f'Mở phiên mới trước lần chạy tới: <code>vnstock auth {esc(src)}</code>.</div>')
    key = ctx.get("key") or {}
    if key.get("state") in ("SOON", "DUE"):
        src = str(key["source"])
        (red if key["state"] == "DUE" else out).append(f'<div class="card banner{" bad" if key["state"] == "DUE" else ""}">Khóa API {esc(src.upper())} '
                   + (f"đã hết hạn ngày {esc(cm.vn_date(key['due_on']))}: không lấy được báo cáo tài chính mới. "
                      if key["state"] == "DUE" else f"còn {esc(key['days_left'])} ngày (hết hạn {esc(cm.vn_date(key['due_on']))}). ")
                   + f"Tạo khóa mới trên trang {esc(src.upper())} rồi lưu bằng <code>vnstock keys set {esc(src)}</code> trong terminal của bạn.</div>")
    for o in ctx.get("channels") or []:
        if o["on"] and o["blocked"]:
            red.append(f'<div class="card banner bad" role="alert"><b>Kênh {esc(o["title"])} đã bị ngắt</b> vì token hoặc cuộc trò chuyện không '
                       f'đúng: điện thoại không nhận được cảnh báo. Thiết lập lại: <code>ai-scanner alerts setup {esc(o["channel"])}</code>.</div>')
        elif o["on"] and o["unsent_high"]:
            red.append(f'<div class="card banner bad" role="alert"><b>{esc(o["unsent_high"])} cảnh báo quan trọng chưa gửi được qua '
                       f'{esc(o["title"])}.</b> Xem tại Hộp thư trên máy.</div>')
    mt = ctx.get("method")
    if mt and mt["state"] == "DECAY":
        red.append('<div class="card banner bad" role="alert"><b>Phương pháp lọc: SUY GIẢM.</b> Cách chọn ứng viên gần đây kém mức trung bình hoặc '
                   f'sụt giảm quá mức (backtest tới {esc(cm.vn_date(mt["data_to"]))}). <a href="/backtest">Xem Kiểm nghiệm</a></div>')
    if (ctx.get("backup") or {}).get("state") in ("none", "stale"):
        out.append(f'<div class="card banner">{esc(backup_line(ctx["backup"]))} <a href="/system">Mở trang Hệ thống</a></div>')
    out += rebase_notices(ctx.get("rebased") or [], ctx["token"], board_url(*ctx["args"], z=ctx.get("size")))
    if c["asof"] is None or c["asof"] < ctx["expected"]:
        behind = ctx.get("behind")
        red.append(f'<div class="card banner bad" role="alert"><b>Giá chưa cập nhật.</b> Dữ liệu ngày {esc(cm.vn_date(c["asof"]))}'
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
    return red, out


def _groups(ctx: dict, path: str = "/board") -> str:
    """Every group with its number of names, folded under the selected one."""
    links = []
    for g, name in GROUPS:
        n = (len(ctx["context"]["market"].get("sectors", [])) if g == "sector"
             else len(ctx["results"]["rows"]) + len(ctx["results"]["pending"]) if g == "results" else ctx["counts"].get(g, 0))
        cls = " ".join(x for x in ("on" if g == ctx["group"] else "", "warn" if g == "holding_review" and n else "",
                                   "sub" if g in SUB else "") if x)
        if g in HEADERS:
            links.append(f'<div class="hd">{esc(HEADERS[g])}</div>')
        attr = f' class="{cls}"' if cls else ""
        links.append(f'<a href="{esc(board_url(g, path=path))}"{attr}><span>{esc(name)}</span><span>{n}</span></a>')
    asof = cm.vn_date(ctx["context"]["asof"])[:5]
    title = _title(ctx) + (f", đã chốt {asof}" if ctx["group"] == "signal" else "")
    return f'<details class="groups"><summary>{esc(title)}<span>{len(ctx["rows"])}</span></summary><nav>{"".join(links)}</nav></details>'


def _title(ctx: dict) -> str:
    g, i = ctx["group"], ctx.get("sector")
    return GROUP_NAMES[g] + (f" · {sector_name(i)}" if i else "")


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


def _empty(g: str) -> str:
    return "Nhóm này không có mã nào." + (" Danh sách trống không nói gì về thị trường." if g in ("setup", "candidate") else "")


def _sizes(ctx: dict, path: str) -> str:
    """Size filter with the number of names of the group in each: the four add up to the group. The chosen one links back to all."""
    z, (g, t, *rest) = ctx.get("size"), ctx["args"]
    n = {k: 0 for k, _, _ in SIZES}
    for r in ctx["all_rows"]:
        n[size_of(r["metrics"])] += 1
    return '<div class="sizes">' + "".join(
        f'<a href="{esc(board_url(g, None, *rest, z="all" if k == z else k, path=path))}"{" class=on" if k == z else ""} '
        f'title="{n[k]} mã{". Bấm lần nữa để xem mọi cỡ" if k == z else ""}">{esc(name)} <small>{n[k]}</small></a>' for k, name, _ in SIZES) + "</div>"


def _names(ctx: dict) -> str:
    """The left pane: size, group, and the group's names."""
    g, _, s, d, x, i = ctx["args"]
    if g == "sector" and not i:
        rows = "".join(f'<tr><td><a href="{esc(board_url("sector", i=r["icb"]))}">{esc(sector_name(r["icb"]))}</a></td><td class="n">{r["names"]}</td></tr>'
                       for r in ctx["context"]["market"].get("sectors", []))
    elif g == "results":
        rows = '<tr><td class="mut">Kết quả từng kế hoạch nằm ở khung giữa.</td></tr>'
    else:
        body = []
        for r in ctx["rows"]:
            m = r["metrics"]
            sel = ' class="sel"' if r["symbol"] == ctx.get("ticker") else ""
            old = "" if m.get("d") == ctx["context"]["asof"] else f' <small class="mut">giá {esc(cm.vn_date(m.get("d"))[:5])}</small>'
            body.append(f'<tr{sel}><td><a href="{esc(board_url(g, r["symbol"], s, d, x, i, ctx.get("tab"), ctx.get("size")))}" class="{chg_class(m.get("chg_1d"))}">'
                        f'<b>{esc(r["symbol"])}</b></a>{old}{"<br>" + signal_tag(today_signal(m)) if "signal" in r["groups"] else ""}</td>'
                        f'<td class="n"><b>{esc(_cell(m, "close"))}</b></td><td class="n {price_class(m)}">{esc(_cell(m, "chg_1d"))}</td></tr>')
        rows = "".join(body) or f'<tr><td class="mut">{esc(_empty(g))}</td></tr>'
    return f'<section class="pane left">{_sizes(ctx, "/board")}{_groups(ctx)}<div class="names"><table>{rows}</table></div></section>'


def _table(ctx: dict) -> str:
    """The group as a sortable table (the page /signals)."""
    g, t, s, d, x, i = ctx["args"]
    if g == "results":
        return _results(ctx)
    if g == "sector" and not i:
        return sector_table(ctx)
    z, path = ctx.get("size"), "/signals"
    filt = [f'<a href="{esc(board_url(g, t, s, d, e, i, z=z, path=path))}">{f"<b>{name}</b>" if x == e else name}</a>'
            for e, name in ((None, "Mọi sàn"), *((e, e) for e in EXCHANGES))]
    head = []
    for k, label, _, sortable in COLUMNS:
        if sortable:
            nd = "desc" if (s == k and d != "desc") else None
            arrow = (" ▼" if d == "desc" else " ▲") if s == k else ""
            head.append(f'<th><a href="{esc(board_url(g, t, k, nd, x, i, z=z, path=path))}">{esc(label)}{arrow}</a></th>')
        else:
            head.append(f"<th>{esc(label)}</th>")
    body = []
    for r in ctx["rows"]:
        m = r["metrics"]
        cells = [f'<td><a href="{esc(board_url(g, r["symbol"], s, d, x, i, z=z))}"><b>{esc(r["symbol"])}</b></a></td>']
        for _, _, metric, _ in COLUMNS[1:-2]:                    # all but the ticker, the x/7 count and the comment
            klass = " ".join(x_ for x_ in ("" if metric == "exchange" else "n", price_class(m) if metric in ("close", "chg_1d") else "") if x_)
            cells.append(f'<td class="{klass}">{esc(_cell(m, metric))}</td>')
        cells.append(f'<td class="n">{esc(cm.met(r["criteria"]))}</td>')
        first = r["comments"][0]["text"] if r["comments"] else ""
        cells.append(f'<td class="cm" title="{esc(first)}">{esc(first)}</td>')
        body.append(f"<tr>{''.join(cells)}</tr>")
    if not body:
        body.append(f'<tr><td colspan="{len(COLUMNS)}" class="mut">{esc(_empty(g))}</td></tr>')
    note = ""
    if g == "candidate":
        sc = ctx["context"]["market"].get("scan") or {}
        n = sc.get("no_statements")
        note = (f'<p class="small mut">Đạt C1 và C2. Kế hoạch mua chỉ lập cho {esc(sc.get("max_plans", "—"))} mã RS20 '
                "cao nhất, khi xếp hạng đủ độ phủ và giá mới. "
                + (f"{esc(n)} mã được xếp hạng chưa có báo cáo tài chính nên chưa kiểm được lỗ. " if n else "")
                + "Đây là quan sát, không phải khuyến nghị.</p>")
    elif g == "signal":
        note = '<p class="small mut">Mã có tín hiệu ở giá đóng cửa của phiên mới nhất. Chỉ để quan sát: tín hiệu không vào xếp hạng hay kế hoạch mua.</p>'
    elif g == "near":
        note = '<p class="small mut">Thiếu đúng một trong C1 và C2 (sát ngưỡng). Chỉ để quan sát, không lập kế hoạch.</p>'
    elif i:
        note = f'<p class="small"><a href="{esc(board_url("sector", path=path))}">← Mọi ngành</a></p>'
    return (f'<h2>{esc(_title(ctx))} ({len(ctx["rows"])})</h2>{note}<div class="filters small">{"".join(filt)}</div>'
            f'<div class="list"><table><thead><tr>{"".join(head)}</tr></thead><tbody>{"".join(body)}</tbody></table></div>')


def _icon(path: str) -> str:
    return (f'<svg width="18" height="18" viewBox="0 0 18 18" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" '
            f'stroke-linejoin="round" aria-hidden="true"><path d="{path}"/></svg>')


def _buttons(attr: str, items) -> str:
    return "".join(f'<button type="button" class="sec" data-{attr}="{k}">{esc(name)}</button>' for k, name in items)


def _centre(ctx: dict) -> str:
    """The middle pane: one line with the name, price and actions; then the drawing tools and the chart."""
    t, row, g = ctx.get("ticker"), ctx.get("row"), ctx["group"]
    if not t:
        return (_results(ctx) if g == "results" else sector_table(ctx) if g == "sector"
                else '<p class="card mut">Chọn một mã trong danh sách để xem biểu đồ và nhận xét.</p>')
    if row is None:
        return (f'<div class="card">Mã {esc(t)} không có trong ảnh chụp: chỉ cổ phiếu thường đang giao dịch trên HOSE, HNX, UPCoM, '
                "mã đang nắm và mã có kế hoạch mua được phân tích.</div>")
    m, here = row["metrics"], board_url(*ctx["args"], tab=ctx["tab"], z=ctx.get("size"))
    watched = t in ctx.get("watch", set())
    price = ""
    if m.get("close") is not None:
        chg = m["close"] - m["prev_close"] if m.get("prev_close") else None
        price = (f'<span class="px">{esc(cm.num(m["close"], 2))}</span><span class="chg {price_class(m)}">'
                 + (f'{"+" if chg > 0 else ""}{esc(cm.num(chg, 2))} ({esc(cm.pct(m["chg_1d"], 2))})' if chg is not None and m.get("chg_1d") is not None else "") + "</span>")
    about = [m.get("name"), m.get("exchange"), sector_name(m.get("icb")), cm.bn(m["turnover20_vnd"]) + "/phiên" if m.get("turnover20_vnd") else None]
    if m.get("d") != ctx["context"]["asof"]:
        about.insert(0, f"giá ngày {cm.vn_date(m.get('d'))}")
    text = " · ".join(x for x in about if x)
    acts = (f'<a href="/plan?{esc(urlencode({"key": ctx["plan_key"]}))}">Mở kế hoạch mua</a>' if ctx.get("plan_key") else "") + form(
        "watch_remove" if watched else "watch_add", ctx["token"], here, [], "Bỏ theo dõi" if watched else "+ Theo dõi", hidden={"ticker": t}, secondary=True)
    levels = "".join(f'<button type="button" class="sec" data-lv="{k}" title="{esc(LEVEL_HELP[k])}">{esc(name)}</button>' for k, name in LEVELS)
    options = (f'<div><span>Khoảng thời gian</span>{_buttons("range", RANGES)}</div>'
               f'<div><span>Nến</span>{_buttons("tf", (("D", "Ngày"), ("W", "Tuần")))}</div>'
               f'<div><span>Đường trung bình</span>{_buttons("ma", ((k.lower() + str(p), f"{k}{p}") for k, p in (("EMA", 10), ("EMA", 20), ("SMA", 20), ("SMA", 50), ("SMA", 200))))}</div>'
               f'<div><span>Thêm</span>{_buttons("pane", (("rsi", "RSI14"), ("macd", "MACD"), ("limits", "Trần / sàn phiên tới")))}</div>'
               '<div><a href="/holdings">Ghi giao dịch</a></div><p class="small mut" id="chart-notes"></p>')
    tools = "".join(f'<button type="button" data-draw="{k}" title="{esc(tip)}" aria-label="{esc(tip)}">{_icon(path)}</button>' for k, tip, path in DRAWING)
    return (f'<div class="quote"><h2>{esc(t)}</h2>{price}<span class="co mut" title="{esc(text)}">{esc(text)}</span>{acts}'
            f'<div class="lv">{levels}</div><details class="menu"><summary>Hiển thị</summary><div class="opts">{options}</div></details></div>'
            f'<div class="plot"><div class="draw">{tools}</div><div class="canvas"><div id="legend" aria-live="off"></div>'
            f'<div id="chart" data-t="{esc(t)}"></div></div></div>')


NO_SNAPSHOT = ('<div class="card banner">Chưa có ảnh chụp thị trường. Chạy <code>ai-scanner refresh</code> rồi '
               '<code>ai-scanner run</code> để lập bảng.</div>')


def _warnings(ctx: dict) -> str:
    red, other = _banners(ctx)
    more = f'<details><summary class="small mut">{len(other)} lưu ý khác</summary>{"".join(other)}</details>' if other else ""
    return f'<div class="alerts">{"".join(red)}{more}</div>' if red or more else ""


def page(ctx: dict) -> str:
    """The desk's body. ctx: context (latest snapshot or None), counts, group, rows, all_rows (before the size filter), size,
    args (group, ticker, sort, desc, exch, sector: the URL), ticker, row, tab, expected (session date), behind, watch (set),
    token, plan_key, sector_min_names, session, key, rebased, backup."""
    if ctx["context"] is None:
        return NO_SNAPSHOT
    right = panel(ctx) if ctx.get("row") else '<p class="mut">Chưa chọn mã.</p>'
    return (f'{_warnings(ctx)}<div class="desk">{_names(ctx)}<section class="pane mid">{_centre(ctx)}</section>'
            f'<aside class="pane right">{right}</aside></div>{_strip(ctx)}')


def signals_page(ctx: dict) -> str:
    """The same group with every column (spec v7 F22.5)."""
    if ctx["context"] is None:
        return NO_SNAPSHOT
    return f'{_warnings(ctx)}{_groups(ctx, "/signals")}{_sizes(ctx, "/signals")}{_table(ctx)}{_strip(ctx)}'
