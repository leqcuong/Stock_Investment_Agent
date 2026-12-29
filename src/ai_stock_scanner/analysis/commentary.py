"""Deterministic commentary and the 7-criteria checklist (spec v2 6.4, F1.4). No LLM (D7).

Every sentence is a template with a code; every number in it comes from the snapshot. A template is used only when its
condition holds (tests check each one). Sentences describe; they never tell the owner what to do. Blocks are ordered
Risk first, so the short comment of a list row (the first sentence) is a risk when there is one.

When the stock's newest bar is older than the expected session, every sentence carries "(dữ liệu ngày dd/mm/yyyy)".
The checklist count "x/7" is a description, not a score: it is never used to sort or rank.
"""
from __future__ import annotations

from typing import Callable, NamedTuple

from ai_stock_scanner.analysis import factors

BLOCKS = (("risk", "Rủi ro"), ("trend", "Xu hướng"), ("strength", "Sức mạnh tương đối"),
          ("volatility", "Biến động và thanh khoản"), ("position", "Kế hoạch / Vị thế"), ("data", "Dữ liệu"))
BLOCK_ORDER = {b: i for i, (b, _) in enumerate(BLOCKS)}
FORBIDDEN = ("nên mua", "nên bán", "khuyến nghị", "chắc chắn")      # allowed only in DISCLAIMER
DISCLAIMER = ("Chỉ để phân tích, dựa trên giá đã điều chỉnh của nguồn dữ liệu. Đây không phải khuyến nghị mua hoặc bán; "
              "công cụ không đặt lệnh. Các ngưỡng ghi EXPERIMENTAL chưa được kiểm chứng.")
NOT_RANKED_TEXT = {"MISSING_SESSIONS": "thiếu phiên trong 21 phiên gần nhất", "INCOHERENT_OHLC": "giá mở/cao/thấp/đóng không nhất quán",
                   "JUMP_BEYOND_BAND": "có phiên biến động vượt biên độ", "NO_TRADE_ON_ASOF": "không có giao dịch phiên gần nhất",
                   "BELOW_LIQUIDITY_GATE": "thanh khoản dưới ngưỡng", "NOT_IN_UNIVERSE": "không thuộc nhóm cổ phiếu thường"}
RISK_TEXT = {"X1_LOSS": "lợi nhuận cổ đông mẹ 4 quý gần nhất không dương", "X2_NEG_EQUITY": "vốn chủ sở hữu không dương",
             "X3_VOLATILE": f"ATR14 vượt {factors.MAX_ATR_PCT:.0%} mỗi phiên",
             "X5_EXTENDED": f"giá cao hơn SMA20 quá {factors.MAX_ATR_ABOVE_SMA20:.0f} lần ATR14"}      # X4_CEILING has its own sentence, R07


# ------------------------------------------------------------------------------------------------ number formats (vi-VN)
def vnd(x) -> str:
    return f"{round(x):,}".replace(",", ".")


def pct(x, nd: int = 1, sign: bool = True) -> str:
    return (f"{x * 100:+.{nd}f}%" if sign else f"{x * 100:.{nd}f}%").replace(".", ",")


def num(x, nd: int = 1) -> str:
    return f"{x:,.{nd}f}".replace(",", " ").replace(".", ",").replace(" ", ".")


def bn(x) -> str:
    return num(x / 1e9, 0 if x >= 10e9 else 1) + " tỷ"


def vn_date(d: str | None) -> str:
    return f"{d[8:10]}/{d[5:7]}/{d[:4]}" if d else "?"


# ------------------------------------------------------------------------------------------------ context helpers
class Ctx(NamedTuple):
    m: dict                    # metrics of the stock (features + rs20, rs20_pct, rs_reason, exchange)
    h: dict | None             # holding status (holdings/monitor.py), if held
    p: dict | None             # open buy plan (plans/store.py), if any
    mk: dict                   # market state (analysis/market.py)
    rebased: str | None        # date the price history was replaced (--rebase), if recent
    expected: str              # the session the data should reach
    t: dict                    # thresholds: near_stop_pct, atr_lo, atr_hi, min_turnover_vnd, min_ranked, pct_min
    w: dict | None = None      # watchlist state (analysis/watchlist.py), if watched


def _v(c: Ctx, k):
    return c.m.get(k)


def _close(c: Ctx) -> str:
    return vnd(c.m["close"] * 1000)


def _has(c: Ctx, *keys) -> bool:
    return all(c.m.get(k) is not None for k in keys)


def _candidate(c: Ctx) -> bool:
    """Meets C1 and C2: the scan's "Ứng viên" group."""
    m = c.m
    return (_has(c, "close", "sma_20", "score_pct") and m["close"] > m["sma_20"] and m["score_pct"] >= c.t["pct_min"])


def _stop(c: Ctx):
    return c.h.get("stop_vnd") if c.h else None


def _near_stop(c: Ctx) -> bool:
    s = _stop(c)
    return bool(s and _has(c, "close")) and s < c.m["close"] * 1000 <= s * (1 + c.t["near_stop_pct"])


def _breadth(c: Ctx) -> str:
    return pct(c.mk["breadth"], 0, sign=False) if c.mk.get("breadth") is not None else "?"


class Template(NamedTuple):
    code: str
    block: str
    when: Callable[[Ctx], bool]
    text: Callable[[Ctx], str]


TEMPLATES: tuple[Template, ...] = (
    # ---- risk
    Template("R02", "risk", lambda c: bool(c.h) and c.h.get("state") == "INVALIDATED" and _has(c, "close") and bool(_stop(c)),
             lambda c: f"Giá đóng cửa {_close(c)} đã chạm hoặc xuống dưới điểm cắt lỗ {vnd(_stop(c))}."),
    Template("R03", "risk", lambda c: bool(c.h) and c.h.get("state") == "EXIT_REVIEW",
             lambda c: "Vị thế đến mốc xem xét thoát: hết thời gian nắm giữ hoặc chạm dừng lỗ động (thử nghiệm)."),
    Template("R04", "risk", lambda c: bool(c.h) and c.h.get("state") == "TAKE_PROFIT_REVIEW" and _has(c, "close"),
             lambda c: f"Giá đóng cửa {_close(c)} đạt mức mục tiêu của kế hoạch."),
    Template("R01", "risk", _near_stop,
             lambda c: f"Giá {_close(c)} cách điểm cắt lỗ {vnd(_stop(c))} chỉ {pct(c.m['close'] * 1000 / _stop(c) - 1, sign=False)}."),
    Template("R05", "risk", lambda c: bool(c.h) and "NO_PLAN" in (c.h.get("flags") or []),
             lambda c: "Vị thế chưa có điểm cắt lỗ được lưu."),
    Template("R06", "risk", lambda c: _v(c, "at_floor") is True,
             lambda c: f"Phiên {vn_date(c.m['d'])} đóng cửa ở giá sàn: lệnh bán có thể không khớp."),
    Template("R07", "risk", lambda c: _v(c, "at_ceiling") is True,
             lambda c: f"Phiên {vn_date(c.m['d'])} đóng cửa ở giá trần: phiên tới có thể khó mua được ở giá dự kiến."),
    Template("R08", "risk", lambda c: _has(c, "ret_5") and c.m["ret_5"] <= -0.10,
             lambda c: f"Giảm {pct(-c.m['ret_5'], sign=False)} trong 5 phiên."),
    Template("R09", "risk", lambda c: c.mk.get("state") == "WEAKER",
             lambda c: f"Bối cảnh thị trường WEAKER: VNINDEX dưới SMA50 và chỉ {_breadth(c)} mã đủ điều kiện đóng cửa trên SMA20."),
    Template("R10", "risk", lambda c: any(x in RISK_TEXT for x in _v(c, "risks") or ()),
             lambda c: "Rủi ro cần xem (không dùng để loại mã): " + "; ".join(RISK_TEXT[x] for x in c.m["risks"] if x in RISK_TEXT) + "."),
    # ---- trend
    Template("T01", "trend", lambda c: _has(c, "close", "sma_20", "sma_50") and c.m["close"] > c.m["sma_20"] > c.m["sma_50"],
             lambda c: f"Giá {_close(c)} trên SMA20 ({pct(c.m['dist_sma_20'])}) và SMA20 trên SMA50: xu hướng ngắn hạn đi lên."),
    Template("T03", "trend", lambda c: _has(c, "close", "sma_20", "sma_50") and c.m["close"] > c.m["sma_20"] and c.m["sma_20"] <= c.m["sma_50"],
             lambda c: f"Giá {_close(c)} trên SMA20 ({pct(c.m['dist_sma_20'])}) nhưng SMA20 chưa vượt SMA50."),
    Template("T08", "trend", lambda c: _has(c, "close", "sma_20") and not _has(c, "sma_50") and c.m["close"] > c.m["sma_20"],
             lambda c: f"Giá {_close(c)} trên SMA20 ({pct(c.m['dist_sma_20'])})."),
    Template("T02", "trend", lambda c: _has(c, "close", "sma_20") and c.m["close"] < c.m["sma_20"],
             lambda c: f"Giá {_close(c)} dưới SMA20 ({pct(c.m['dist_sma_20'])})."),
    Template("T04", "trend", lambda c: _has(c, "close", "sma_200") and c.m["close"] > c.m["sma_200"],
             lambda c: f"Giá trên SMA200 ({pct(c.m['dist_sma_200'])})."),
    Template("T05", "trend", lambda c: _has(c, "close", "sma_200") and c.m["close"] < c.m["sma_200"],
             lambda c: f"Giá dưới SMA200 ({pct(c.m['dist_sma_200'])})."),
    Template("T06", "trend", lambda c: _has(c, "macd_hist") and c.m["macd_hist"] > 0,
             lambda c: f"MACD {num(c.m['macd'] * 1000, 0)} trên đường tín hiệu {num(c.m['macd_signal'] * 1000, 0)} (chỉ mô tả)."),
    Template("T07", "trend", lambda c: _has(c, "macd_hist") and c.m["macd_hist"] < 0,
             lambda c: f"MACD {num(c.m['macd'] * 1000, 0)} dưới đường tín hiệu {num(c.m['macd_signal'] * 1000, 0)} (chỉ mô tả)."),
    # ---- relative strength and market context
    Template("S01", "strength", lambda c: _has(c, "rs20_pct") and c.m["rs20_pct"] >= c.t["pct_min"],
             lambda c: f"RS20 phân vị {num(c.m['rs20_pct'], 0)}: mạnh hơn {num(c.m['rs20_pct'], 0)}% mã đủ điều kiện trong 20 phiên."),
    Template("S02", "strength", lambda c: _has(c, "rs20_pct") and 50 <= c.m["rs20_pct"] < c.t["pct_min"],
             lambda c: f"RS20 phân vị {num(c.m['rs20_pct'], 0)}: ở nửa trên của nhóm đủ điều kiện."),
    Template("S03", "strength", lambda c: _has(c, "rs20_pct") and c.m["rs20_pct"] < 50,
             lambda c: f"RS20 phân vị {num(c.m['rs20_pct'], 0)}: ở nửa dưới của nhóm đủ điều kiện."),
    Template("S07", "strength", lambda c: _v(c, "rs_reason") is None and _has(c, "rs20") and not _has(c, "rs20_pct"),
             lambda c: f"Không xếp hạng RS20: chưa đủ {c.t['min_ranked']} mã đủ điều kiện để so sánh."),
    Template("S10", "strength", lambda c: _v(c, "rs_reason") is not None,
             lambda c: f"Không xếp hạng RS20: {NOT_RANKED_TEXT.get(c.m['rs_reason'], c.m['rs_reason'])}."),
    Template("S04", "strength", lambda c: _has(c, "ret_20", "ret_60"),
             lambda c: f"Thay đổi 20 phiên {pct(c.m['ret_20'])}; 60 phiên {pct(c.m['ret_60'])}."),
    Template("S05", "strength", lambda c: _has(c, "rsi14") and c.m["rsi14"] >= 70,
             lambda c: f"RSI14 {num(c.m['rsi14'], 0)}: vùng cao (từ 70 trở lên); chỉ mô tả, không phải tín hiệu."),
    Template("S06", "strength", lambda c: _has(c, "rsi14") and c.m["rsi14"] <= 30,
             lambda c: f"RSI14 {num(c.m['rsi14'], 0)}: vùng thấp (từ 30 trở xuống); chỉ mô tả, không phải tín hiệu."),
    Template("S08", "strength", lambda c: c.mk.get("state") == "STRONGER",
             lambda c: f"Bối cảnh thị trường STRONGER: VNINDEX trên SMA50 và {_breadth(c)} mã đủ điều kiện đóng cửa trên SMA20."),
    Template("S09", "strength", lambda c: c.mk.get("state") == "MIXED",
             lambda c: f"Bối cảnh thị trường MIXED: VNINDEX {'trên' if c.mk.get('vnindex_above_sma50') else 'dưới'} SMA50, "
                       f"{_breadth(c)} mã đủ điều kiện đóng cửa trên SMA20."),
    # ---- volatility and liquidity
    Template("V01", "volatility", lambda c: _has(c, "atr14_pct") and c.m["atr14_pct"] > c.t["atr_hi"],
             lambda c: f"Biến động lớn: ATR14 {pct(c.m['atr14_pct'], sign=False)}/phiên, vượt khoảng cắt lỗ mặc định "
                       f"{pct(c.t['atr_lo'], 0, False)}–{pct(c.t['atr_hi'], 0, False)}."),
    Template("V02", "volatility", lambda c: _has(c, "atr14_pct") and c.m["atr14_pct"] < c.t["atr_lo"],
             lambda c: f"Biến động thấp: ATR14 {pct(c.m['atr14_pct'], sign=False)}/phiên, dưới khoảng cắt lỗ mặc định "
                       f"{pct(c.t['atr_lo'], 0, False)}–{pct(c.t['atr_hi'], 0, False)}."),
    Template("V03", "volatility", lambda c: _has(c, "atr14_pct") and c.t["atr_lo"] <= c.m["atr14_pct"] <= c.t["atr_hi"],
             lambda c: f"ATR14 {pct(c.m['atr14_pct'], sign=False)}/phiên, trong khoảng cắt lỗ mặc định "
                       f"{pct(c.t['atr_lo'], 0, False)}–{pct(c.t['atr_hi'], 0, False)}."),
    Template("V04", "volatility", lambda c: _has(c, "vol_ratio") and c.m["vol_ratio"] >= 2,
             lambda c: f"Khối lượng phiên gần nhất gấp {num(c.m['vol_ratio'])} lần trung vị 20 phiên."),
    Template("V05", "volatility", lambda c: _has(c, "vol_ratio") and c.m["vol_ratio"] <= 0.5,
             lambda c: f"Khối lượng phiên gần nhất chỉ bằng {num(c.m['vol_ratio'])} lần trung vị 20 phiên."),
    Template("L01", "volatility", lambda c: _has(c, "turnover20_vnd") and c.m["turnover20_vnd"] < c.t["min_turnover_vnd"],
             lambda c: f"Thanh khoản thấp: GTGD trung vị 20 phiên {bn(c.m['turnover20_vnd'])}, dưới ngưỡng {bn(c.t['min_turnover_vnd'])}."),
    Template("L02", "volatility", lambda c: _has(c, "turnover20_vnd") and c.m["turnover20_vnd"] >= c.t["min_turnover_vnd"],
             lambda c: f"GTGD trung vị 20 phiên {bn(c.m['turnover20_vnd'])}, đạt ngưỡng {bn(c.t['min_turnover_vnd'])}."),
    # ---- plan / position
    Template("P01", "position", lambda c: bool(c.h) and bool(c.h.get("quantity")),
             lambda c: f"Đang nắm {vnd(c.h['quantity'])} cp"
                       + (f", giá vốn {vnd(c.h['avg_cost_vnd'])}" if c.h.get("avg_cost_vnd") else "")
                       + (f", lãi/lỗ tạm tính {pct(c.h['unrealised_pct'] / 100)}" if c.h.get("unrealised_pct") is not None else "")
                       + (f", cắt lỗ {vnd(c.h['stop_vnd'])}" if c.h.get("stop_vnd") else "") + "."),
    Template("P02", "position", lambda c: bool(c.p),
             lambda c: f"Kế hoạch mua có điều kiện cho phiên {vn_date(c.p['entry_session'])}: giá vào không vượt "
                       f"{vnd(c.p['entry_cap_vnd'])}" + (f"; cắt lỗ {vnd(c.p['stop_vnd'])}" if c.p.get("stop_vnd") else "")
                       + f" ({c.p['plan_key']})."),
    Template("P03", "position", lambda c: c.m.get("exchange") == "UPCOM" and (bool(c.p) or _candidate(c)),
             lambda c: "UPCoM: ngoài phạm vi mô phỏng khớp lệnh (ADR-009); giá vào và cắt lỗ chỉ để tham khảo."),
    Template("W01", "position", lambda c: bool(c.w) and c.w["state"] == "ENTRY_SETUP",
             lambda c: "Theo dõi: đạt điều kiện thiết lập (C1 và C2), EXPERIMENTAL."),
    Template("W02", "position", lambda c: bool(c.w) and c.w["state"] == "WEAKENING",
             lambda c: "Theo dõi: điều kiện thiết lập yếu đi ("
                       + ("phiên trước đạt thiết lập" if "WAS_SETUP" in c.w["reasons"] else "giá vừa cắt xuống dưới SMA20") + ")."),
    Template("W03", "position", lambda c: bool(c.w) and c.w["state"] == "WAIT",
             lambda c: "Theo dõi: chờ, chưa đạt "
                       + ", ".join({"MISSING_C1": "C1", "MISSING_C2": "C2", "BELOW_LIQUIDITY_GATE": "ngưỡng thanh khoản"}.get(r, r)
                                   for r in c.w["reasons"]) + "."),
    Template("W04", "position", lambda c: bool(c.w) and c.w["state"] == "INSUFFICIENT_DATA",
             lambda c: "Theo dõi: thiếu dữ liệu để đánh giá."),
    Template("W05", "position", lambda c: bool(c.w) and c.w["state"] == "HELD",
             lambda c: "Theo dõi: đang nắm giữ, xử lý theo vị thế."),
    # ---- data
    Template("D07", "data", lambda c: not _has(c, "close"),
             lambda c: "Không có dữ liệu giá cho mã này."),
    Template("D01", "data", lambda c: bool(c.rebased),
             lambda c: f"Lịch sử giá được điều chỉnh ngày {vn_date(c.rebased)}; kiểm tra cổ tức/cổ phiếu thưởng."),
    Template("D02", "data", lambda c: _has(c, "d") and c.m["d"] < c.expected,
             lambda c: f"Dữ liệu của mã dừng ở phiên {vn_date(c.m['d'])}, chậm hơn phiên {vn_date(c.expected)}."),
    Template("D03", "data", lambda c: _has(c, "close") and c.m.get("sessions", 0) < 21,
             lambda c: f"Chỉ có {c.m['sessions']} phiên dữ liệu: nhiều chỉ báo chưa tính được."),
    Template("D04", "data", lambda c: _has(c, "close") and c.m.get("sessions", 0) >= 21 and not _has(c, "sma_200"),
             lambda c: f"Chưa đủ 200 phiên để tính SMA200 (có {c.m['sessions']} phiên)."),
    Template("D05", "data", lambda c: "FIN_UNKNOWN" in (_v(c, "flags") or ()),
             lambda c: "Chưa có báo cáo tài chính còn hiệu lực: chưa kiểm được lỗ và vốn chủ âm."),
)
CODES = tuple(t.code for t in TEMPLATES)


def comments(c: Ctx) -> list[dict]:
    """Every template whose condition holds, Risk block first; the stale-data suffix on each sentence."""
    stale = c.m.get("d") is None or c.m["d"] < c.expected
    suffix = f" (dữ liệu ngày {vn_date(c.m['d'])})" if stale and c.m.get("d") else ""
    out = [{"code": t.code, "block": t.block, "text": t.text(c) + suffix} for t in TEMPLATES if t.when(c)]
    return sorted(out, key=lambda x: BLOCK_ORDER[x["block"]])       # stable: template order inside a block


def checklist(c: Ctx) -> list[dict]:
    """C1..C7: ok True / False, or None when it cannot be decided (never counted as met)."""
    m = c.m

    def cmp(a, b, f):
        return None if m.get(a) is None or m.get(b) is None else f(m[a], m[b])
    atr = m.get("atr14_pct")
    st = c.mk.get("state")
    return [
        {"id": "C1", "label": "Giá đóng cửa trên SMA20", "ok": cmp("close", "sma_20", lambda x, y: x > y)},
        {"id": "C2", "label": f"RS20 từ phân vị {num(c.t['pct_min'], 0)} trở lên",
         "ok": None if m.get("score_pct") is None else m["score_pct"] >= c.t["pct_min"]},
        {"id": "C3", "label": f"Thanh khoản đạt ngưỡng R06 ({bn(c.t['min_turnover_vnd'])})",
         "ok": None if m.get("turnover20_vnd") is None else m["turnover20_vnd"] >= c.t["min_turnover_vnd"]},
        {"id": "C4", "label": f"ATR14 trong khoảng {pct(c.t['atr_lo'], 0, False)}–{pct(c.t['atr_hi'], 0, False)} (EXPERIMENTAL)",
         "ok": None if atr is None else c.t["atr_lo"] <= atr <= c.t["atr_hi"]},
        {"id": "C5", "label": "Phiên gần nhất không đóng cửa ở giá trần",
         "ok": None if m.get("at_ceiling") is None else not m["at_ceiling"]},
        {"id": "C6", "label": f"Dữ liệu mới tới phiên {vn_date(c.expected)}", "ok": m.get("d") == c.expected},
        {"id": "C7", "label": "Thị trường không ở trạng thái WEAKER (EXPERIMENTAL)",
         "ok": None if st in (None, "UNKNOWN") else st != "WEAKER"},
    ]


def met(criteria: list[dict]) -> str:
    return f"{sum(1 for x in criteria if x['ok'] is True)}/{len(criteria)}"


# ------------------------------------------------------------------------------------------------ text for the CLI
def render_text(row: dict, market: dict | None = None) -> str:
    """`ai-scanner analyze`: the stored snapshot row of one stock, as plain text."""
    m = row["metrics"]
    head = f"{row['symbol']}  {m.get('exchange') or '?'}"
    if m.get("name"):
        head += f"  {m['name']}"
    L = [head]
    if m.get("close") is not None:
        L.append(f"Giá {vnd(m['close'] * 1000)} ngày {vn_date(m.get('d'))}"
                 + (f" ({pct(m['chg_1d'])})" if m.get("chg_1d") is not None else "")
                 + (f" · trần {vnd(m['ceiling_vnd'])} / sàn {vnd(m['floor_vnd'])} phiên tới" if m.get("ceiling_vnd") else ""))
    L.append(f"Ảnh chụp phiên {vn_date(row['session'])} (lần {row['vintage']})"
             + (f" · thị trường {market['state']}" if market else ""))
    for block, title in BLOCKS:
        lines = [x["text"] for x in row["comments"] if x["block"] == block]
        if lines:
            L += ["", title.upper()] + [f"  - {t}" for t in lines]
    L += ["", f"BẢNG {len(row['criteria'])} TIÊU CHÍ  {met(row['criteria'])}  (mô tả, không phải điểm xếp hạng)"]
    for x in row["criteria"]:
        L.append(f"  {x['id']}  {'ĐẠT  ' if x['ok'] is True else 'KHÔNG' if x['ok'] is False else '  —  '}  {x['label']}")
    L += ["", DISCLAIMER]
    return "\n".join(L)
