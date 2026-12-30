"""The statement score out of 10 of the desk's "Hồ sơ" tab (spec v7 F25): ten yes/no questions about the newest statements, with the
figure and the period behind each answer. Thresholds are EXPERIMENTAL. The score describes; it is not in the filter, the ranking
or a plan (MF-v1 had these figures and did not pass its backtest).

Items per company type: the table of F25. An item whose figure is missing is left out and the rest is scaled to 10, never
counted as 0 (F25.1); with fewer than MIN_ITEMS items there is no score. Everything is computed when the page is viewed, except the
sector medians of P/E and P/B, which need every company and are stored by the daily run (`valuations`).
"""
from __future__ import annotations

import datetime as dt
import statistics

from ai_stock_scanner.analysis import commentary as cm
from ai_stock_scanner.analysis import fundamentals as fu

MIN_ITEMS = {"securities": 5, "insurance": 5}     # they have six items: 1, 2, 3, 4, 8 and 10
MIN_ITEMS_DEFAULT = 7
MIN_PEERS = 5                                     # companies of the sector with a value, below: no median
ORDER = (2, 4, 6, 5, 1, 3, 8, 7, 10, 9)           # which strengths and weaknesses are told first
MAX_TOLD = 3
WIND = 0.02                                       # sector median RS20 beyond this is a tail or a head wind
HIGH_DEBT = 2.0
NO_NPL = "Nguồn không có nợ xấu và nợ nhóm 2; xem thuyết minh báo cáo tài chính của ngân hàng."


def word(score: float) -> str:
    return "Khá" if score >= 6 else "Trung bình" if score >= 4 else "Yếu"


def _bn(x: float) -> str:
    return cm.bn(x) if x >= 0 else "-" + cm.bn(-x)


def _x(x: float) -> str:
    return cm.num(x, 2) + " lần"


def _p(x: float) -> str:
    return cm.pct(x, 1, False)


def _steps(x: float | None, full: float, half: float, *, high: bool) -> float | None:
    if x is None:
        return None
    return (1.0 if x >= full else 0.5 if x >= half else 0.0) if high else (1.0 if x <= full else 0.5 if x <= half else 0.0)


def items(fs: fu.Statements, mets: list[dict], pb: float | None = None, sector: float | None = None) -> list[dict]:
    """[{n, label, points, text}] for the company's type; `points` is None when a figure is missing. `pb`: the bank's P/B, `sector`: the median of
    the sector (P/B for a bank, P/E otherwise), both from the daily run."""
    by, kind = {m["id"]: m for m in mets}, fs.company_type
    isp, bsp = fs.periods("IS"), fs.periods("BS")
    p, b = (isp[-1] if isp else None), (bsp[-1] if bsp else None)
    q, at = fu.label(p), fu.label(b)
    out = []

    def add(n: int, label: str, points: float | bool | None, text: str) -> None:
        out.append({"n": n, "label": label, "points": None if points is None else float(points), "text": text if points is not None else "thiếu số liệu"})

    def ttm(st: str, line: str, back: int = 0) -> float | None:
        vals = [fs.v(st, line, fu.shift(p, k + back)) if p else None for k in range(4)]
        return None if None in vals else sum(vals)

    def ratio(a: float | None, d: float | None) -> float | None:
        return None if a is None or not d or d <= 0 else a / d

    def year(line: str) -> tuple[float | None, float | None]:
        return (fs.v("BS", line, b), fs.v("BS", line, fu.shift(b, 4))) if b else (None, None)

    def growth(n: int, what: str, line: str) -> None:
        now, was = fs.v("IS", line, p), fs.v("IS", line, fu.shift(p, 4)) if p else None
        if now is None or was is None:
            return add(n, f"{what} quý tăng so với cùng kỳ", None, "")
        change = (f"{'tăng' if now >= was else 'giảm'} {_p(abs(now / was - 1))} so với cùng kỳ ({_bn(now)})" if was > 0 and now > 0
                  else f"{_bn(now)}, cùng kỳ {_bn(was)}")
        add(n, f"{what} quý tăng so với cùng kỳ", now > was and now > 0, f"{what} {q} {change}")

    def trend(n: int, what: str, now: float | None, was: float | None, up: bool) -> None:
        add(n, f"{what} {'tăng' if up else 'giảm'}", None if None in (now, was) else now > was if up else now < was,
            "" if None in (now, was) else f"{what} 4 quý tới {q} là {_p(now)}, năm trước {_p(was)}")

    profit = ttm("IS", fu.PARENT_PROFIT)
    add(1, "Lãi 4 quý dương", None if profit is None else profit > 0, "" if profit is None else f"Lợi nhuận cổ đông mẹ 4 quý tới {q}: {_bn(profit)}")
    growth(2, "Lợi nhuận", fu.PARENT_PROFIT)
    growth(3, "Thu nhập hoạt động" if kind == "bank" else "Doanh thu", fu.REVENUE.get(kind, "IS_NET_REVENUE"))
    roe = by["M06"]["value"]
    add(4, "ROE từ 15% (từ 10%: nửa điểm)", _steps(roe, 0.15, 0.10, high=True), "" if roe is None else f"ROE 4 quý tới {q} là {_p(roe)}")
    if kind == "bank":
        growth(5, "Thu nhập lãi thuần", "IS_NET_INTEREST_INCOME")
        income = [ttm("IS", "IS_TOTAL_OPERATING_INCOME", k) for k in (0, 4)]
        cost = [ttm("IS", "IS_OPERATING_EXPENSES", k) for k in (0, 4)]
        trend(6, "Tỷ lệ chi phí trên thu nhập", *(ratio(None if c is None else abs(c), i) for c, i in zip(cost, income)), up=False)
        before = [ttm("IS", "IS_OPERATING_PROFIT_BEFORE_PROVISION_FOR_CREDIT_LOSSES", k) for k in (0, 4)]
        loss = [ttm("IS", "IS_PROVISION_FOR_CREDIT_LOSSES", k) for k in (0, 4)]
        trend(7, "Dự phòng trên lợi nhuận trước dự phòng", *(ratio(None if x is None else abs(x), i) for x, i in zip(loss, before)), up=False)
        cap = ratio(fs.v("BS", "BS_EQUITY", b), fs.v("BS", "BS_TOTAL_ASSETS", b))
        add(8, "Vốn chủ trên tài sản từ 8% (từ 6%: nửa điểm)", _steps(cap, 0.08, 0.06, high=True), "" if cap is None else f"Vốn chủ trên tài sản cuối {at} là {_p(cap)}")
        dep, loan = (None if None in v or v[1] <= 0 else v[0] / v[1] - 1 for v in (year("BS_CUSTOMER_DEPOSITS"), year("BS_LOANS_TO_CUSTOMERS")))
        add(9, "Tiền gửi tăng nhanh hơn cho vay", None if None in (dep, loan) else dep > loan,
            "" if None in (dep, loan) else f"Một năm tới cuối {at}: tiền gửi {cm.pct(dep)}, cho vay {cm.pct(loan)}")
        add(10, "P/B không cao hơn trung vị ngành", None if None in (pb, sector) else pb <= sector,
            "" if None in (pb, sector) else f"P/B {_x(pb)}, trung vị ngành {_x(sector)}")
        return out
    if kind not in fu.FINANCIAL_TYPES:
        cash, npat = ttm("CF", "CF_NET_CASH_FLOWS_FROM_OPERATING_ACTIVITIES"), ttm("IS", "IS_NET_PROFIT_AFTER_TAX")
        add(5, "Dòng tiền kinh doanh 4 quý dương", None if cash is None else cash > 0, "" if cash is None else f"Dòng tiền kinh doanh 4 quý tới {q}: {_bn(cash)}")
        # next to a loss any cash flow looks good, so the question is only asked of a company that earns something
        known = None not in (cash, npat) and npat > 0
        add(6, "Dòng tiền kinh doanh không thấp hơn lãi", cash >= npat if known else None,
            f"Dòng tiền kinh doanh 4 quý tới {q} bằng {_x(cash / npat)} lợi nhuận sau thuế" if known else "")
        trend(7, "Biên lãi gộp", *(ratio(ttm("IS", "IS_GROSS_PROFIT", k), ttm("IS", "IS_NET_REVENUE", k)) for k in (0, 4)), up=True)
    debt = by["M10"]
    add(8, "Nợ phải trả trên vốn chủ tới 1 lần (tới 2: nửa điểm)", 0.0 if debt["reason"] == "NEG_EQUITY" else _steps(debt["value"], 1.0, 2.0, high=False),
        f"Vốn chủ sở hữu âm cuối {at}" if debt["value"] is None else f"Nợ phải trả bằng {_x(debt['value'])} vốn chủ cuối {at}")
    if kind not in fu.FINANCIAL_TYPES:
        now, was = (ratio(*v) for v in zip(year("BS_SHORT_TERM_ASSETS"), year("BS_SHORT_TERM_LIABILITIES")))
        add(9, "Thanh toán hiện hành từ 1 và không giảm", None if None in (now, was) else now >= 1 and now >= was,
            "" if None in (now, was) else f"Thanh toán hiện hành cuối {at} là {_x(now)}, năm trước {_x(was)}")
    pe = by["M15"]
    loss_making = pe["reason"] == "NOT_MEANINGFUL"
    add(10, "P/E dương và không cao hơn trung vị ngành", 0.0 if loss_making else None if None in (pe["value"], sector) else pe["value"] <= sector,
        f"Không có P/E vì EPS 4 quý tới {q} không dương" if loss_making else "" if None in (pe["value"], sector) else f"P/E {_x(pe['value'])}, trung vị ngành {_x(sector)}")
    return out


def checks(fs: fu.Statements, mets: list[dict], today: dt.date) -> list[str]:
    """ "Cần kiểm chứng": what the figures cannot settle (F25.5)."""
    by, out = {m["id"]: m for m in mets}, [n["text"] for n in fu.comments(fs, mets, today) if n["code"] == "F04"]
    if any("SHARE_COUNT_CHANGED" in by[k]["flags"] for k in ("M14", "M15")):
        out.append("Số cổ phiếu đổi trong 4 quý gần nhất: EPS và P/E được tính lại theo số cổ phiếu mới nhất.")
    if "CA_AFTER_PERIOD" in by["M15"]["flags"]:
        out.append("Giá đã điều chỉnh sau ngày cuối kỳ (cổ tức hoặc thưởng): P/E và P/B có thể lệch.")
    if fs.company_type not in fu.FINANCIAL_TYPES:
        if (by["M10"]["value"] or 0) > HIGH_DEBT:
            out.append(f"Nợ phải trả gấp {_x(by['M10']['value'])} vốn chủ: xem phần nợ vay và lịch trả nợ trong thuyết minh.")
        if by["M12"]["value"] is not None and by["M12"]["value"] < 0:
            out.append("Có lãi nhưng dòng tiền kinh doanh âm: xem phải thu và tồn kho.")
    return out + ([NO_NPL] if fs.company_type == "bank" else [])


def card(fs: fu.Statements, mets: list[dict], today: dt.date, *, pb: float | None = None, sector: float | None = None) -> dict:
    """{score, word, items, counted, strong, weak, checks, period}; `score` is None when too few items could be computed."""
    all_ = items(fs, mets, pb, sector)
    got = [x for x in all_ if x["points"] is not None]
    score = round(10 * sum(x["points"] for x in got) / len(got), 1) if len(got) >= MIN_ITEMS.get(fs.company_type, MIN_ITEMS_DEFAULT) else None
    told = sorted(got, key=lambda x: ORDER.index(x["n"]))
    return {"score": score, "word": word(score) if score is not None else "Chưa đủ số liệu", "items": sorted(all_, key=lambda x: x["n"]), "counted": len(got),
            "strong": [x["text"] for x in told if x["points"] == 1][:MAX_TOLD], "weak": [x["text"] for x in told if x["points"] == 0][:MAX_TOLD],
            "checks": checks(fs, mets, today), "period": fu.as_of(fs)[0]}


def valuations(names: list[dict]) -> dict:
    """{pe: {icb: median}, pb: {icb: median}, bank_pb: {symbol: P/B}} from [{symbol, icb, type, pe, pb}]: P/B for banks (the source has no share
    count for them), P/E for the others. Only positive values count, and a sector needs MIN_PEERS of them."""
    by: dict[str, dict[str, list[float]]] = {"pe": {}, "pb": {}}
    for x in names:
        kind = "pb" if x["type"] == "bank" else "pe"
        if x["icb"] and x[kind] is not None and x[kind] > 0:
            by[kind].setdefault(x["icb"], []).append(x[kind])
    return {kind: {k: round(statistics.median(v), 4) for k, v in sorted(d.items()) if len(v) >= MIN_PEERS} for kind, d in by.items()} | {
        "bank_pb": {x["symbol"]: round(x["pb"], 4) for x in names if x["type"] == "bank" and x["pb"] is not None}}


def peers(valuation: dict, symbol: str, icb: str | None, company_type: str | None) -> dict:
    """The arguments `pb` and `sector` of `card` for one company, from the stored `valuations` ({} in older snapshots)."""
    return {"pb": valuation.get("bank_pb", {}).get(symbol), "sector": valuation.get("pb" if company_type == "bank" else "pe", {}).get(icb)}


def wind(sectors: list[dict], icb: str | None) -> tuple[str, float | None]:
    """(word, median RS20) of the stock's sector (F25.6)."""
    m = next((x["median_rs20"] for x in sectors if x["icb"] == icb), None)
    return ("chưa đủ mã" if m is None else "Thuận" if m > WIND else "Ngược" if m < -WIND else "Trung tính"), m
