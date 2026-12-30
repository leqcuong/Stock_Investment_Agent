"""The desk's right panel (spec v7 F22): what is known about the selected company. Vietnamese, server-rendered.

Tabs: profile (statement score, strengths, weaknesses, sector and index), price signals, comments with the seven criteria,
technical overview, financial statements. Every dynamic value goes through `esc`.
"""
from __future__ import annotations

import re

from ai_stock_scanner.analysis import commentary as cm
from ai_stock_scanner.analysis import fundamentals as fu
from ai_stock_scanner.analysis import scorecard as sc
from ai_stock_scanner.analysis.signals import SIGNALS
from ai_stock_scanner.backtest.signals import past
from ai_stock_scanner.ui.market import LIGHT
from ai_stock_scanner.ui.views import board_url, chg_class, esc

TABS = (("pf", "Hồ sơ"), ("sg", "Tín hiệu"), ("cm", "Nhận xét"), ("ov", "Kỹ thuật"), ("fin", "Tài chính"))


def kv(pairs) -> str:
    """Label / value cells; `cls` is one of this module's colour classes, never data."""
    cells = []
    for label, value, cls in pairs:
        attr = f' class="{cls}"' if cls else ""
        cells.append(f"<div><span>{esc(label)}</span><span{attr}>{esc(value)}</span></div>")
    return f'<div class="kv">{"".join(cells)}</div>'


FIGURE = re.compile(r"[+-]?\d[\d.,]*(?:%| tỷ| lần)")
WORD_TONE = {"Khá": "up", "Trung bình": "ref", "Yếu": "dn"}
NO_STATEMENTS = ("Chạy <code>ai-scanner fundamentals</code>.", "Đặt <code>fundamentals.source: fhsc</code> trong file cấu hình, lưu khóa bằng "
                 "<code>vnstock keys set fhsc</code> trong terminal của bạn, rồi chạy <code>ai-scanner fundamentals</code>.")


def _missing(ctx: dict) -> str:
    return f'<div class="card mut">Chưa có báo cáo tài chính cho mã này. {NO_STATEMENTS[0 if ctx.get("fin_source") else 1]}</div>'


def _tiles(row: dict, market: dict) -> str:
    """The sector's wind, the stock against VN-Index over 60 sessions (F25.6) and its place in the RS20 ranking."""
    m = row["metrics"]
    wind, med = sc.wind(market.get("sectors", []), m.get("icb"))
    index = next((x.get("ret_60") for x in market.get("strip", []) if x["symbol"] == "VNINDEX"), None)
    gap = m["ret_60"] - index if None not in (m.get("ret_60"), index) else None
    rank = m.get("rs20_pct")

    def tile(name: str, value: str, under: str, cls: str = "") -> str:
        return f'<div class="box {cls}">{esc(name)}<b>{esc(value)}</b>{esc(under)}</div>'
    return ('<div class="tiles">' + tile("Gió ngành", wind, "RS20 " + cm.pct(med) if med is not None else "", chg_class(med) if wind in ("Thuận", "Ngược") else "")
            + tile("So VN-Index", "—" if gap is None else ("+" if gap > 0 else "") + cm.num(gap * 100, 1), "điểm %, 60 phiên", chg_class(gap) if gap else "")
            + tile("Hạng RS20", "—" if rank is None else cm.num(rank, 0), "trên 100" if rank is not None else "không xếp hạng") + "</div>")


def _box(title: str, lines: list[str], cls: str) -> str:
    """A coloured box with one line per sentence, its figures in bold."""
    items = "".join(f"<li>{FIGURE.sub(lambda x: f'<b>{x.group()}</b>', esc(x))}</li>" for x in lines)
    return f'<div class="box {cls}"><h3>{esc(title)}</h3><ul>{items}</ul></div>' if lines else ""


def _score(c: dict) -> str:
    """The score with its ten marks; the items open on request."""
    tone = WORD_TONE.get(c["word"], "")
    mark = {1.0: ("ok", "1"), 0.5: ("ref", "0,5"), 0.0: ("no", "0"), None: ("mut", "—")}
    rows = "".join(f'<tr><td class="n {mark[x["points"]][0]}">{mark[x["points"]][1]}</td><td>{esc(x["label"])}<br><span class="small mut">{esc(x["text"])}</span></td></tr>'
                   for x in c["items"])
    fill = [max(0.0, min(1.0, (c["score"] or 0) - k)) for k in range(10)]
    return (f'<div class="box"><div class="pair"><span>Điểm báo cáo tài chính</span><span>kỳ {esc(fu.label(c["period"]))}</span></div>'
            f'<div class="big"><span><span class="score {tone}">{esc(cm.num(c["score"], 1) if c["score"] is not None else "—")}</span><span class="mut">/10</span></span>'
            f'<span><span class="badge {tone}">{esc(c["word"])}</span><br><span class="small mut">tính được {c["counted"]}/{len(c["items"])} mục</span></span></div>'
            f'<div class="seg {tone}" aria-hidden="true">{"".join(f"<i><span style='width:{100 * x:.0f}%'></span></i>" for x in fill)}</div>'
            f'<details><summary>Từng mục</summary><table>{rows}</table>'
            '<p class="small mut">Tính bằng quy tắc từ số liệu của nguồn, ngưỡng EXPERIMENTAL. Điểm mô tả báo cáo tài chính, không vào bộ lọc hay kế hoạch mua.</p></details></div>')


def _profile(ctx: dict) -> str:
    """The "Hồ sơ" tab: the statement score, the surroundings, today's signal with its past, what speaks for and against."""
    m, market = ctx["row"]["metrics"], ctx["context"]["market"]
    cls, word = LIGHT.get(ctx["context"]["state"], LIGHT["UNKNOWN"])
    around = _tiles(ctx["row"], market) + (f'<div class="box {cls}"><b class="{cls}">Đèn thị trường: {esc(word[:1].lower() + word[1:])}</b></div>' if cls != "mut" else "")
    last = (m.get("signals") or [None])[-1]
    if last and "signal" in ctx["row"]["groups"]:
        around += (f'<div class="box"><p>Tín hiệu phiên này: {signal_tag(last)}</p>'
                   f'<p class="small ref">{esc(past((ctx.get("study") or {}).get(last["code"])))}</p></div>')
    if not ctx.get("fin"):
        return around + _missing(ctx)
    c, ai = ctx["fin"]["card"], ctx["fin"].get("ai")
    note = (f'<div class="box"><h3>Diễn giải của AI</h3><p>{esc(ai["text"])}</p><p class="small mut">AI ({esc(ai["model"])}) viết ngày {esc(cm.vn_date(ai["at"]))} từ '
            "các mục của điểm. Các con số đã được đối chiếu tự động, cách lập luận thì chưa: hãy tự kiểm tra lại.</p></div>") if ai else ""
    return (_score(c) + around + _box("Điểm mạnh", c["strong"], "up") + _box("Điểm yếu", c["weak"], "dn") + _box("Cần kiểm chứng", c["checks"], "ref") + note)


def _prices(m: dict) -> str:
    """The session's figures, in thousand VND like the chart."""
    def px(x):
        return cm.num(x, 2) if x is not None else "—"
    return kv([("Tham chiếu", px(m.get("prev_close")), "ref"), ("Trần phiên tới", px(m["ceiling_vnd"] / 1000 if m.get("ceiling_vnd") else None), "ce"),
               ("Sàn phiên tới", px(m["floor_vnd"] / 1000 if m.get("floor_vnd") else None), "fl"), ("Mở cửa", px(m.get("open")), ""), ("Cao", px(m.get("high")), ""),
               ("Thấp", px(m.get("low")), ""), ("Khối lượng", cm.vnd(m["volume"]) if m.get("volume") is not None else "—", ""),
               ("Giá trị", cm.bn(m["value_vnd"]) if m.get("value_vnd") else "—", ""), ("Cao 52 tuần", px(m.get("hi_52w")), ""), ("Thấp 52 tuần", px(m.get("lo_52w")), "")])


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
    return (_prices(m) + kv([("RS20 so VNINDEX", pct("rs20"), chg_class(m.get("rs20"))), ("Phân vị RS20", cm.num(m["rs20_pct"], 0) if m.get("rs20_pct") is not None else "—", ""),
                 ("Lợi suất 5 phiên", pct("ret_5"), chg_class(m.get("ret_5"))), ("Lợi suất 20 phiên", pct("ret_20"), chg_class(m.get("ret_20"))),
                 ("Lợi suất 60 phiên", pct("ret_60"), chg_class(m.get("ret_60"))), ("So SMA20", pct("dist_sma_20"), chg_class(m.get("dist_sma_20"))),
                 ("So SMA50", pct("dist_sma_50"), chg_class(m.get("dist_sma_50"))), ("So SMA200", pct("dist_sma_200"), chg_class(m.get("dist_sma_200"))),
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
        return _missing(ctx)
    fs, period, got = f["fs"], f["period"], f["retrieved"]
    head = (f'<p><b>Kỳ {esc(fu.label(period))}</b>, lấy ngày {esc(cm.vn_date(got))} · nguồn {esc(str(f["source"] or "").upper())}'
            + (f' · <span class="mut">mẫu báo cáo {esc(fs.company_type)}</span>' if fs.company_type and fs.company_type != "regular" else "")
            + "</p>")
    notes = "".join(f"<li>{esc(n['text'])}</li>" for n in f["notes"])
    failed = "".join(f'<li class="no">Lần lấy gần nhất của báo cáo {esc(fu.STATEMENT_NAMES.get(st, st))} không thành công ({esc(code)}); '
                     "số dưới đây là của lần lấy trước.</li>" for st, code in fs.failed.items())
    qs = f["quarters"]
    qrows = "".join(f'<tr><td>{esc(fu.label(q["period"]))}</td><td class="n">{esc(cm.bn(q["revenue"]) if q["revenue"] is not None else "—")}</td>'
                    f'<td class="n {chg_class(q["profit"])}">{esc((cm.bn(q["profit"]) if q["profit"] >= 0 else "-" + cm.bn(-q["profit"])) if q["profit"] is not None else "—")}</td></tr>'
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
            "Các số này để tham khảo: xếp hạng và kế hoạch mua không dùng số nào ở đây. "
            "Dữ liệu của nguồn chỉ dùng cho chủ khóa, không phân phối lại.</p></div>")


def signal_tag(s: dict | None) -> str:
    return f'<span class="sig {SIGNALS[s["code"]].tone}">{esc(SIGNALS[s["code"]].name)}</span>' if s else ""


def _signals(row: dict, study: dict) -> str:
    """The latest signals with what each one means and what it was followed by in the past (F24.5)."""
    found = (row["metrics"].get("signals") or [])[::-1]
    if not found:
        return '<p class="mut">Chưa có tín hiệu nào trong lịch sử đã tải của mã này.</p>'
    body = "".join(f'<tr><td>{esc(cm.vn_date(x["d"]))}</td><td>{signal_tag(x)}<br><span class="small">{esc(SIGNALS[x["code"]].means)}</span><br>'
                   f'<span class="small mut">Khối lượng {esc(cm.num(x["vol"], 1))} lần trung bình 20 phiên trước.</span><br>'
                   f'<span class="small ref">{esc(past(study.get(x["code"])))}</span></td></tr>' for x in found)
    return (f'<table>{body}</table><p class="small mut">Tín hiệu mô tả điều đã xảy ra ở giá đóng cửa. Nó không phải lời gợi ý và không vào xếp hạng '
            'hay kế hoạch mua. Kết quả quá khứ đo trên mã thanh khoản của HOSE; bảng đầy đủ ở <a href="/backtest">Kiểm nghiệm</a>.</p>')


def panel(ctx: dict) -> str:
    """The tabs and the selected one, for the stock in ctx["row"]."""
    row, tab = ctx["row"], ctx["tab"]
    tabs = "".join(f'<a href="{esc(board_url(*ctx["args"], tab=k, z=ctx.get("size")))}"{" class=on" if k == tab else ""}>{esc(lbl)}</a>' for k, lbl in TABS)
    body = (_overview(row, ctx.get("fin")) if tab == "ov" else _financials(ctx) if tab == "fin" else _signals(row, ctx.get("study") or {}) if tab == "sg"
            else _commentary(row) if tab == "cm" else _profile(ctx))
    return f'<div class="tabs">{tabs}<button type="button" id="fold" title="Thu hoặc mở khung này" aria-label="Thu hoặc mở khung này" hidden>◨</button></div>{body}'
