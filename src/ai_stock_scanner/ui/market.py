"""The page "Thị trường" (spec v7 F22.5, v8 F28) and the header's market light. End-of-day figures only, and observational:
nothing here ranks a stock. Vietnamese, server-rendered; the layout follows the owner's reference (three columns: indices and
breadth, the heat map, liquidity and movers), then the sectors and the world figures."""
from __future__ import annotations

import datetime as dt

from ai_stock_scanner.analysis import commentary as cm
from ai_stock_scanner.analysis.market import sector_name
from ai_stock_scanner.ui import draw
from ai_stock_scanner.ui.views import board_url, chg_class, esc, panel, price_class, tabs

LIGHT = {"WEAKER": ("dn", "Thị trường yếu"), "MIXED": ("ref", "Thị trường lẫn lộn"), "STRONGER": ("up", "Thị trường mạnh"),
         "UNKNOWN": ("mut", "Chưa rõ thị trường")}

INDEX_VI = {"VNINDEX": "VN-Index", "HNXINDEX": "HNX", "UPCOMINDEX": "UPCOM"}     # short tab names; VN30 is itself
INDEX_SESSIONS, BREADTH_SESSIONS = 60, 30         # drawn in the index charts and in the breadth chart
VOLUME_SESSIONS, VOLUME_MEAN = 20, 5              # columns of the liquidity chart, and the sessions of its line
WORLD = (("SPX", "S&P 500"), ("BZ", "Dầu Brent"), ("DXY", "DXY"))                 # on the desk's strip
PANORAMA = (("Chỉ số châu Á", (("N225", "Nikkei 225"), ("KS11", "KOSPI"), ("HSI", "Hang Seng"), ("SSEC", "Thượng Hải"))),
            ("Chỉ số Mỹ", (("SPX", "S&P 500"), ("IXIC", "Nasdaq"), ("DJI", "Dow Jones"))),
            ("Hàng hóa và đô la", (("XAU", "Vàng (USD/oz)"), ("BZ", "Dầu Brent (USD/thùng)"), ("CL", "Dầu WTI (USD/thùng)"), ("DXY", "Chỉ số DXY"))))
WORLD_MAX_AGE = 7                 # calendar days
# Heat map tiles carry white text, so they are darker than the text colours (4.5:1, tests/test_ui_theme.py)
TILES = {"ce": ("#9A3FD1", "Trần"), "up": ("#17805A", "Tăng"), "ref": ("#946300", "Đứng"), "dn": ("#CB3446", "Giảm"), "fl": ("#0F7490", "Sàn")}
MAP_W, MAP_H, MAP_HEAD = 780, 660, 20             # the proportions the tiles are laid out for; the page scales them

CSS = """
main.market{max-width:none;margin:0;padding:.6rem .6rem 2rem}main.market>h1{position:absolute;width:1px;height:1px;overflow:hidden;clip-path:inset(50%)}
main.market>footer{padding:0 .6rem}
.m3{display:grid;grid-template-columns:minmax(19rem,24rem) minmax(0,1fr) minmax(19rem,24rem);gap:.6rem;align-items:start}.m2{display:grid;grid-template-columns:minmax(0,3fr) minmax(0,2fr);gap:.6rem;align-items:start}
.col{display:grid;gap:.6rem;min-width:0}.m2{margin-top:.6rem}
.px{font-size:1.5rem;font-weight:700;font-variant-numeric:tabular-nums}.pair{display:flex;justify-content:space-between;gap:.5rem;flex-wrap:wrap}.pair b{font-variant-numeric:tabular-nums}
.five{display:flex;justify-content:space-between;flex-wrap:wrap;gap:.2rem .6rem;font-size:.85rem;margin:.2rem 0 .5rem}
.map{position:relative;height:clamp(30rem,43vw,46rem)}.map section{position:absolute}.map section>a{display:block;height:1.2rem;font-size:.78rem;font-weight:600;color:var(--mut);text-decoration:none;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.map section>a:hover{color:var(--fg)}.map section>div{position:absolute;inset:1.2rem 5px 5px 0}
.t{position:absolute;container-type:size;display:grid;place-items:center;text-decoration:none;color:#fff;border:1px solid var(--surface);border-radius:3px;overflow:hidden}.t:hover{filter:brightness(1.2)}
.t>span{text-align:center;line-height:1.25;font-size:.74rem;font-variant-numeric:tabular-nums}.t b,.t i{display:none;font-style:normal}
@container (min-width:28px) and (min-height:15px){.t b{display:block}}@container (min-width:44px) and (min-height:32px){.t i{display:block}}
@container (min-width:90px) and (min-height:56px){.t>span{font-size:.92rem}}
""" + "".join(f".t.{k},.key .{k}{{background:{c}}}" for k, (c, _) in TILES.items()) + """
.key{display:flex;gap:.3rem .9rem;flex-wrap:wrap;margin:.6rem 0 0;font-size:.8rem;color:var(--mut)}.key i{display:inline-block;width:.7rem;height:.7rem;border-radius:2px;margin-right:.35rem;vertical-align:-.05rem}.key .bar{background:var(--info)}.key .avg{background:var(--ref);height:2px;vertical-align:.2rem}
.quotes td{padding:.45rem .3rem}.quotes a{color:var(--fg);text-decoration:none}.quotes a:hover{color:var(--link)}
.sbar{display:grid;grid-template-columns:9rem 1fr 3.8rem;gap:.4rem;align-items:center;font-size:.82rem;padding:.16rem 0}
.sbar a{color:var(--fg);text-decoration:none;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.sbar a:hover{color:var(--link)}
.wl{max-height:17rem;overflow:auto}
.wcs{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:.5rem;margin-bottom:.8rem}.wc{border:1px solid var(--line);border-radius:10px;padding:.55rem .7rem;font-size:.85rem}.wc>b{display:block;font-size:1.02rem;font-variant-numeric:tabular-nums}.wc .fig{margin-top:.4rem}
@media (max-width:1199px){.m3,.m2{grid-template-columns:minmax(0,1fr) minmax(0,1fr)}.m3>.col:nth-child(2){grid-column:1 / -1;grid-row:1}}
@media (max-width:799px){.m3,.m2{grid-template-columns:minmax(0,1fr)}.map{height:40rem}.wcs{grid-template-columns:repeat(2,minmax(0,1fr))}}
"""


def _day(d: str) -> str:
    return cm.vn_date(d)[:5]


def _millions(v: float) -> str:
    return f"{cm.num(v / 1e6, 1)} triệu cp"


# ------------------------------------------------------------------------------------------------ left: indices, breadth, sectors
def _index(ix: dict, days: list, asof: str) -> str:
    """One index: close, change, a line of its closes and the volume. `days`: its bars; [] without the price database."""
    chg, cls = ix.get("chg_1d"), chg_class(ix.get("chg_1d")) or "ref"
    moved = f"{cm.num(days[-1].close - days[-2].close, 2)} ({cm.pct(chg, 2)})" if chg is not None and len(days) > 1 else cm.pct(chg, 2) if chg is not None else ""
    out = f'<span class="px">{esc(cm.num(ix["close"], 2))}</span> <span class="{cls}">{esc("+" if chg and chg > 0 and len(days) > 1 else "")}{esc(moved)}</span>'
    if ix["d"] < asof:
        out += f'<div class="small ref">Nguồn chưa có giá mới: đây là số của phiên {esc(cm.vn_date(ix["d"]))}.</div>'
    if len(days) < 2:
        return out
    closes = [x.close for x in days]
    trend = draw.trend(closes)
    out += draw.area(closes, [f"{cm.vn_date(x.d)}: {cm.num(x.close, 2)}" for x in days], (_day(days[0].d), _day(days[-1].d)),
                     [(v, cm.num(v, 0)) for v in (max(closes), min(closes))], f"{ix['symbol']}, giá đóng cửa {len(days)} phiên", trend)
    return out + (f'<div class="pair small"><span class="mut">{len(days)} phiên: <b class="{trend}">{esc(cm.pct(closes[-1] / closes[0] - 1))}</b></span>'
                  f'<span class="mut">KLGD: <b>{esc(_millions(days[-1].volume) if days[-1].volume else "—")}</b></span></div>')


def _breadth(day: dict, rows: list[dict], history: list[tuple]) -> str:
    """Ceiling, up, unchanged, down and floor today (they add up to `priced`), and the same names over the last sessions."""
    n = {k: 0 for k in TILES}
    for r in rows:
        n[price_class(r["metrics"])] += 1
    five = "".join(f'<span class="{k}">{name}: <b>{n[k]}</b></span>' for k, (_, name) in TILES.items())
    fig = ""
    if len(history) > 1:
        fig = draw.shares([(dn, flat, up) for _, up, flat, dn in history], ("dn", "ref", "up"),
                          [f"{cm.vn_date(d)}: {up} tăng, {flat} đứng, {dn} giảm" for d, up, flat, dn in history],
                          (_day(history[0][0]), _day(history[-1][0])), f"Tỷ lệ mã tăng, đứng, giảm trong {len(history)} phiên")
    return panel("Độ rộng thị trường", f'<div class="five">{five}</div>{fig}',
                 f"Trong {day['priced']} mã đã tải giá phiên {cm.vn_date(day['asof'])}, không phải toàn thị trường.")


def _sector_bars(ctx: dict) -> str:
    secs = [r for r in ctx["context"]["market"].get("sectors", []) if r["median_rs20"] is not None]
    if not secs:
        return ""
    top = max(abs(r["median_rs20"]) for r in secs) or 1
    bars = []
    for r in secs:
        v = r["median_rs20"]
        w = 50 * abs(v) / top
        pos = f"left:50%;width:{w:.1f}%;background:var(--up)" if v >= 0 else f"left:{50 - w:.1f}%;width:{w:.1f}%;background:var(--down)"
        bars.append(f'<div class="sbar"><a href="{esc(board_url("sector", i=r["icb"]))}" title="{esc(sector_name(r["icb"]))}">'
                    f'{esc(sector_name(r["icb"]))}</a><div class="track" aria-hidden="true"><span class="zero"></span>'
                    f'<span style="{pos}"></span></div><span class="n {chg_class(v)}">{esc(cm.pct(v))}</span></div>')
    return panel("Ngành: RS20 trung vị", "".join(bars), f"So với VNINDEX, ngành có từ {ctx.get('sector_min_names')} mã đủ điều kiện.")


# ------------------------------------------------------------------------------------------------ centre: heat map, foreign flow
def _map(rows: list[dict], metric: str, shown) -> str:
    """One tile per name, its area in proportion to `metric`, inside its ICB level-2 sector; largest first."""
    by: dict[str | None, list[dict]] = {}
    for r in sorted(rows, key=lambda r: (-(r["metrics"].get(metric) or 0), r["symbol"])):
        if r["metrics"].get(metric):
            by.setdefault(r["metrics"].get("icb"), []).append(r)
    weigh = {k: sum(r["metrics"][metric] for r in g) for k, g in by.items()}
    order = sorted(by, key=lambda k: -weigh[k])

    def box(x, y, w, h, of_w, of_h):
        return f"left:{100 * x / of_w:.2f}%;top:{100 * y / of_h:.2f}%;width:{100 * w / of_w:.2f}%;height:{100 * h / of_h:.2f}%"
    out = []
    for k, (x, y, w, h) in zip(order, draw.squarify([weigh[k] for k in order], 0, 0, MAP_W, MAP_H)):
        name, inner = sector_name(k), max(h - MAP_HEAD, 1)
        tiles = []
        for r, rect in zip(by[k], draw.squarify([r["metrics"][metric] for r in by[k]], 0, 0, w, inner)):
            m, chg = r["metrics"], cm.pct(r["metrics"]["chg_1d"], 2)
            tiles.append(f'<a class="t {price_class(m)}" style="{box(*rect, w, inner)}" href="{esc(board_url("all", r["symbol"]))}" '
                         f'title="{esc(r["symbol"])} · {esc(name)} · {esc(cm.num(m["close"], 2))} · {esc(chg)} · {esc(shown(m[metric]))}">'
                         f'<span><b>{esc(r["symbol"])}</b><i>{esc(chg)}</i></span></a>')
        out.append(f'<section style="{box(x, y, w, h, MAP_W, MAP_H)}"><a href="{esc(board_url("sector", i=k) if k else board_url("sector"))}" title="{esc(name)}: '
                   f'{len(by[k])} mã, {esc(shown(weigh[k]))}">{esc(name)}</a><div>{"".join(tiles)}</div></section>')
    return f'<div class="map">{"".join(out)}</div>'


def _heat(rows: list[dict]) -> str:
    if not rows:
        return panel("Bản đồ nhiệt", '<p class="mut">Chưa có mã nào có giá phiên này.</p>')
    key = "".join(f'<span><i class="{k}"></i>{name}</span>' for k, (_, name) in TILES.items())
    return panel("Bản đồ nhiệt", tabs("map", [("Giá trị giao dịch", _map(rows, "value_vnd", cm.bn)), ("Khối lượng", _map(rows, "volume", _millions))])
                 + f'<div class="key">{key}</div>',
                 f"{len(rows)} mã đã tải giá, theo ngành ICB cấp 2. Ô càng lớn thì giao dịch càng nhiều. Bấm vào mã để mở biểu đồ, bấm tên ngành để xem danh sách.")


def _foreign(context: dict) -> str:
    f = (context["market"].get("world") or {}).get("foreign")
    if not f:
        return ""
    cells = [(name, f[k], cls) for name, k, cls in (("Mua", "buy_vnd", "up"), ("Bán", "sell_vnd", "dn")) if f.get(k)] + [
        ("Mua ròng" if f["net_vnd"] >= 0 else "Bán ròng", abs(f["net_vnd"]), chg_class(f["net_vnd"]))]
    body = '<div class="pair">' + "".join(f'<div><span class="mut small">{name}</span><br><b class="px {cls}">{esc(cm.bn(v))}</b></div>' for name, v, cls in cells) + "</div>"
    past = f.get("history") or []                                                # absent in snapshots before spec v8
    if len(past) > 1:
        body += f'<p class="small mut">Giá trị ròng {len(past)} phiên</p>' + draw.columns(
            [v for _, v in past], [f"{cm.vn_date(d)}: {'mua' if v >= 0 else 'bán'} ròng {cm.bn(abs(v))}" for d, v in past], (_day(past[0][0]), _day(past[-1][0])),
            f"Khối ngoại mua bán ròng {len(past)} phiên", classes=[chg_class(v) for _, v in past], w=760, h=170)
    return panel(f"Khối ngoại phiên {_day(f['d'])}", body, "Trên các mã của VN-Index.")


# ------------------------------------------------------------------------------------------------ right: liquidity, movers, watched names
def _liquidity(days: list) -> str:
    vols = [x.volume for x in days]
    if len(vols) < VOLUME_SESSIONS + VOLUME_MEAN:
        return ""
    mean = [sum(vols[i - VOLUME_MEAN:i]) / VOLUME_MEAN for i in range(len(vols) - VOLUME_SESSIONS, len(vols))]      # the sessions before each one
    last, text = days[-VOLUME_SESSIONS:], cm.pct(vols[-1] / mean[-1] - 1) if mean[-1] else "—"
    fig = draw.columns([x.volume for x in last], [f"{cm.vn_date(x.d)}: {_millions(x.volume)}, trung bình {VOLUME_MEAN} phiên trước {_millions(a)}" for x, a in zip(last, mean)],
                       (_day(last[0].d), _day(last[-1].d)), f"Khối lượng VN-Index {VOLUME_SESSIONS} phiên", line=mean)
    return panel("Thanh khoản VN-Index", f'<div class="pair"><b class="px">{esc(_millions(vols[-1]))}</b><span class="mut small">so với trung bình<br>{VOLUME_MEAN} phiên trước: '
                 f'<b>{esc(text)}</b></span></div>{fig}<div class="key"><span><i class="bar"></i>Khối lượng phiên</span><span><i class="avg"></i>Trung bình {VOLUME_MEAN} phiên trước</span></div>')


def _quotes(rows: list[dict], value: bool = False) -> str:
    """[{symbol, close, chg_1d, value_vnd, class}] as a small table."""
    body = "".join(f'<tr><td><a href="{esc(board_url("all", r["symbol"]))}"><b>{esc(r["symbol"])}</b></a></td><td class="n">{esc(cm.num(r["close"], 2) if r["close"] else "—")}</td>'
                   f'<td class="n {r.get("class", chg_class(r["chg_1d"]))}">{esc(cm.pct(r["chg_1d"], 2) if r["chg_1d"] is not None else r.get("note", "—"))}</td>'
                   + (f'<td class="n">{esc(cm.bn(r["value_vnd"]) if r.get("value_vnd") else "—")}</td>' if value else "") + "</tr>" for r in rows)
    head = f'<tr><th>Mã</th><th class="n">Giá</th><th class="n">Thay đổi</th>{"<th class=n>GTGD</th>" if value else ""}</tr>'
    return f'<table class="quotes">{head}{body}</table>' if rows else '<p class="mut">Không có mã.</p>'


def _movers(ctx: dict) -> str:
    """The day's movers among liquid names (observational)."""
    mv = ctx["context"]["market"].get("movers")
    if not mv:
        return ""
    at = {r["symbol"]: price_class(r["metrics"]) for r in ctx.get("rows") or []}
    lists = {k: [r | {"class": at.get(r["symbol"], chg_class(r["chg_1d"]))} for r in mv[k]] for k in ("up", "down", "value")}
    return panel("Góc nhìn cổ phiếu", tabs("mv", [("Tăng mạnh", _quotes(lists["up"])), ("Giảm mạnh", _quotes(lists["down"])), ("Giá trị giao dịch", _quotes(lists["value"], True))]),
                 f"Phiên {cm.vn_date(ctx['context']['asof'])}, chỉ {mv['liquid']} mã thanh khoản (GTGD20 từ 10 tỷ). Quan sát, không phải tín hiệu.")


def _watched(rows: list[dict], asof: str) -> str:
    items = []
    for r in rows:
        m, fresh = r["metrics"], r["metrics"].get("d") == asof
        items.append({"symbol": r["symbol"], "close": m.get("close"), "chg_1d": m.get("chg_1d") if fresh else None, "class": price_class(m) if fresh else "mut",
                      "note": f"giá {_day(m['d'])}" if m.get("d") else "chưa có giá"})
    return panel("Mã đang theo dõi", f'<div class="wl">{_quotes(items)}</div>' + '<p class="small"><a href="/journal">Thêm hoặc bỏ mã</a></p>')


# ------------------------------------------------------------------------------------------------ below: sectors, world
def _fresh(context: dict) -> dict[str, dict | None]:
    """{code: its figures} of the snapshot; None when they are older than WORLD_MAX_AGE days. {} in snapshots made without them."""
    w = context["market"].get("world")
    oldest = (dt.date.fromisoformat(context["asof"]) - dt.timedelta(days=WORLD_MAX_AGE)).isoformat() if context.get("asof") else ""
    return {k: x if x and x["d"] >= oldest else None for k, x in (("FOREIGN", w["foreign"]), *((x["code"], x) for x in w["items"]))} if w else {}


def world(context: dict) -> list[tuple[str, str, str, str]]:
    """[(name, value, date, colour class)] of the foreign flow and three world figures (F26), for the desk's strip. A figure that
    was not read, or is too old, shows "—"."""
    have = _fresh(context)

    def one(name, x, value, chg):
        return (name, value(x), _day(x["d"]), chg_class(x[chg])) if x else (name, "—", "", "mut")
    return [one("Khối ngoại", have["FOREIGN"], lambda x: f"{'mua' if x['net_vnd'] >= 0 else 'bán'} ròng {cm.bn(abs(x['net_vnd']))}", "net_vnd")] + [
        one(name, have.get(code), lambda x: f"{cm.num(x['close'], 2)} {cm.pct(x['chg'], 2)}", "chg") for code, name in WORLD] if have else []


def _panorama(context: dict) -> str:
    have, out = _fresh(context), []
    for title, codes in PANORAMA:
        cards = []
        for code, name in codes:
            if code not in have:                                                # not read, or a snapshot before spec v8
                continue
            x = have[code]
            cards.append(f'<div class="wc"><span class="mut">{esc(name)}</span><b>{esc(cm.num(x["close"], 2))}</b><span class="{chg_class(x["chg"])}">{esc(cm.pct(x["chg"], 2))}</span> '
                         f'<span class="mut small">{esc(_day(x["d"]))}</span>{draw.spark(x.get("spark") or [])}</div>' if x else
                         f'<div class="wc"><span class="mut">{esc(name)}</span><b>—</b></div>')
        if cards:
            out.append(f'<h3>{title}</h3><div class="wcs">{"".join(cards)}</div>')
    return panel("Toàn cảnh thị trường", "".join(out), "Giá đóng cửa của ngày ghi trên thẻ, so với phiên trước đó.") if out else ""


def sector_table(ctx: dict) -> str:
    """`g=sector` without a sector: one row per ICB level-2 code; the names add up to the eligible count (A-F4-b)."""
    c = ctx["context"]
    secs, n_min = c["market"].get("sectors", []), ctx.get("sector_min_names")
    body = []
    for r in secs:
        state = ("" if r["status"] == "OK" else f"không đủ mã (cần {n_min})" if r["status"] == "TOO_FEW_NAMES"
                 else "chưa có mã ngành")
        rs = '<td class="n">—</td>' if r["median_rs20"] is None else f'<td class="n {chg_class(r["median_rs20"])}">{esc(cm.pct(r["median_rs20"]))}</td>'
        body.append(f'<tr><td><a href="{esc(board_url("sector", i=r["icb"]))}">{esc(sector_name(r["icb"]))}</a></td>'
                    f'<td>{esc(r["icb"] if r["icb"] != "UNCLASSIFIED" else "—")}</td><td class="n">{r["names"]}</td>{rs}<td class="mut">{esc(state)}</td></tr>')
    total = sum(r["names"] for r in secs)
    return (f'<h2>Theo ngành ({len(secs)})</h2><p class="small mut">ICB cấp 2, chỉ mã đủ điều kiện xếp hạng RS20: '
            f'tổng {total} mã. RS20 trung vị so với VNINDEX, chỉ để quan sát; không chặn kế hoạch mua.</p>'
            '<div class="list"><table><thead><tr><th>Ngành</th><th>Mã ICB</th><th class="n">Số mã</th><th class="n">RS20 trung vị</th><th></th></tr>'
            f'</thead><tbody>{"".join(body) or "<tr><td colspan=5 class=mut>Chưa có mã đủ điều kiện.</td></tr>"}</tbody></table></div>')


# ------------------------------------------------------------------------------------------------ header, page
def top_bar(context: dict | None, *, keys: bool = True) -> str:
    """The header's market light (always with its word), VN-Index, the day's breadth, and the ticker search. `keys`: the page has
    the script behind the shortcut "/"."""
    out = []
    if context:
        m = context["market"]
        cls, word = LIGHT.get(context["state"], LIGHT["UNKNOWN"])
        out.append(f'<span class="{cls}" title="Trạng thái {esc(context["state"])}, EXPERIMENTAL">● <b>{word}</b></span>')
        ix = next((x for x in m.get("strip", []) if x["symbol"] == "VNINDEX" and x.get("close") is not None), None)
        if ix:
            chg = ix.get("chg_1d")
            out.append(f'<span>VN-Index <b>{esc(cm.num(ix["close"], 2))}</b> <span class="{chg_class(chg)}">'
                       f'{esc(cm.pct(chg, 2) if chg is not None else "")}</span> <small class="mut">chốt {esc(_day(context["asof"]))}</small></span>')
        day = m.get("day")
        if day and day["priced"]:
            parts = "".join(f'<span style="flex:{day[k]};background:var(--{c})"></span>' for k, c in (("up", "up"), ("flat", "mut"), ("down", "down")))
            out.append(f'<span class="adv" title="{day["up"]} mã tăng, {day["flat"]} đứng, {day["down"]} giảm, trong {day["priced"]} mã đã tải giá phiên này">'
                       f'<b class="up">{day["up"]}</b><i aria-hidden="true">{parts}</i><b class="dn">{day["down"]}</b></span>')
    return (f'<div class="top">{"".join(out)}<form method="get" action="/board" role="search"><input name="t" id="find" maxlength="12" '
            f'placeholder="Tìm mã" aria-label="Tìm mã" autocomplete="off">{"<kbd>/</kbd>" if keys else ""}<button type="submit">Xem</button></form>'
            '<a href="" title="Tải lại trang" aria-label="Tải lại trang">↻</a></div>')


def page(ctx: dict) -> str:
    """ctx: context (latest snapshot or None), sector_min_names, rows (names priced on its newest session), watch (rows of the
    watched names), history (`snapshot.market_history`; None without the price database)."""
    c = ctx["context"]
    if c is None or not c.get("asof"):
        return '<div class="panel banner">Chưa có ảnh chụp thị trường. Chạy <code>ai-scanner refresh</code> rồi <code>ai-scanner run</code>.</div>'
    m, hist = c["market"], ctx["history"] or {"index": {}, "breadth": []}
    strip = [x for x in m.get("strip", []) if x.get("close") is not None]
    index = panel("Chỉ số", tabs("ix", [(INDEX_VI.get(x["symbol"], x["symbol"]), _index(x, hist["index"].get(x["symbol"], []), c["asof"])) for x in strip])) if strip else ""
    day = m.get("day")
    left = index + (_breadth(day, ctx["rows"], hist["breadth"]) if day and day["priced"] else "") + _sector_bars(ctx)
    right = _liquidity(hist["index"].get("VNINDEX", [])) + _movers(ctx) + (_watched(ctx["watch"], c["asof"]) if ctx["watch"] else "")
    return (f'<div class="m3"><div class="col">{left}</div><div class="col">{_heat(ctx["rows"])}{_foreign(c)}</div><div class="col">{right}</div></div>'
            f'<div class="m2"><section class="panel">{sector_table(ctx)}</section>{_panorama(c)}</div>')
