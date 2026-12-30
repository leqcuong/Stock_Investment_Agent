"""Financial-statement metrics of one stock (spec v3 S11c, research R07 section 5), read-only from fundamentals.sqlite.

Statements are VND; bar prices are thousand VND, so price-over-earnings ratios multiply the close by 1,000 (A-F5-c).
Quarterly income and cash-flow lines are standalone quarters; TTM = the last four consecutive quarters. Every metric is
{id, label, value, unit, period, reason, flags}: `value` is None exactly when `reason` says why (never a 0 for a missing
number, A-F5-e); `flags` are caveats shown next to a value. M01-M21 describe; they never enter the checklist, the ranking
or the daily run's fingerprint (F5.3). The risk rules and the MF-v1 score (analysis/factors.py) use `facts` instead:
the same statements, but only the quarters that were public on a given day. Comments F01-F04 are made when the page is viewed, not stored.
"""
from __future__ import annotations

import datetime as dt
import sqlite3
from dataclasses import dataclass, field

from ai_stock_scanner.analysis.features import PRICE_UNIT

FINANCIAL_TYPES = ("bank", "securities", "insurance")      # vendor company_type with their own statement templates
STALE_DAYS = 120                                          # a latest statement this long after its period end is pointed out
SHARE_DRIFT = 0.02                                        # derived share count moving more than this in 4 quarters
QUARTERS_SHOWN = 8
REPORT_LAG_DAYS = {1: 60, 2: 60, 3: 60, 4: 105}           # spec v6 F17.6: a quarter counts as public this long after its end
COLLECTION_START = "2026-12-25"                           # the first read: later quarters also have a true first-seen date
FACT_MAX_AGE_DAYS = 290                                   # the newest public quarter ended longer ago: treated as unknown
REVENUE = {"bank": "IS_TOTAL_OPERATING_INCOME", "securities": "IS_REVENUE",       # else IS_NET_REVENUE, blank for these types
           "insurance": "IS_TOTAL_NET_REVENUE_FROM_INSURANCE_BUSINESS"}
PARENT_PROFIT = "IS_PROFIT_AFTER_TAX_FOR_SHAREHOLDERS_OF_PARENT_COMPANY"
REASON_TEXT = {"NO_DATA": "chưa có dữ liệu", "MISSING_LINE": "nguồn không có dòng này", "NO_PRIOR": "thiếu kỳ so sánh",
               "NEG_BASE": "kỳ gốc âm hoặc bằng 0", "NEG_EQUITY": "vốn chủ âm", "NOT_MEANINGFUL": "không có ý nghĩa (LN âm hoặc gần 0)",
               "NOT_COMPUTABLE_SECTOR": "không áp dụng cho ngân hàng, bảo hiểm, chứng khoán", "NO_PRICE": "chưa có giá",
               "INSUFFICIENT_QUARTERS": "chưa đủ 4 quý liên tiếp"}
FLAG_TEXT = {"BASIS_UNKNOWN": "LN cổ đông mẹ / tổng vốn chủ (gồm cổ đông thiểu số)", "DERIVED": "suy ra (LN mẹ / EPS)",
             "SHARE_COUNT_CHANGED": "số cổ phiếu đổi trong 4 quý: tính lại bằng LN mẹ TTM / số cổ phiếu mới nhất",
             "CA_AFTER_PERIOD": "giá đã điều chỉnh sau ngày cuối kỳ (cổ tức/thưởng)", "NOT_EBIT": "gồm thu nhập tài chính, không phải EBIT",
             "SOURCE_ANNUAL": "EPS năm tài chính gần nhất của nguồn", "SOURCE_YEAR_END": "theo giá cuối năm tài chính (nguồn)"}
LABELS = {"M01": "Tăng trưởng doanh thu (cùng kỳ)", "M02": "Tăng trưởng LN cổ đông mẹ (cùng kỳ)", "M03": "Biên lợi nhuận gộp",
          "M04": "Biên lợi nhuận hoạt động", "M05": "Biên lợi nhuận ròng (LN mẹ)", "M06": "ROE (TTM)", "M07": "ROA (TTM)",
          "M08": "Hệ số thanh toán hiện hành", "M09": "Vốn lưu động ròng", "M10": "Nợ phải trả / vốn chủ",
          "M11": "Tăng trưởng tổng tài sản (cùng kỳ)", "M12": "Dòng tiền HĐKD / LN mẹ (TTM)", "M13": "Tỷ lệ dồn tích (TTM)",
          "M14": "EPS (TTM)", "M15": "P/E", "M16": "Số cổ phiếu (suy ra)", "M17": "P/B", "M18": "EV/EBITDA",
          "M19": "Dòng tiền tự do, capex", "M20": "Khả năng trả lãi vay", "M21": "Tỷ suất cổ tức"}
STATEMENT_NAMES = {"IS": "kết quả kinh doanh", "BS": "cân đối kế toán", "CF": "lưu chuyển tiền tệ", "RATIO_Y": "chỉ số năm"}


@dataclass
class Statements:
    symbol: str
    lines: dict[tuple[str, str], dict[str, float | None]]     # (statement, line_id) -> period -> value (latest known)
    meta: dict[str, dict]                                      # statement -> company_type, latest_period, retrieved_at, fetched_at
    company_type: str | None = None
    failed: dict[str, str] = field(default_factory=dict)       # statement -> error code of the latest attempt, when not done
    first_seen: dict[str, str] = field(default_factory=dict)   # income-statement quarter -> when this tool first stored it

    def v(self, st: str, line: str, period: str | None):
        return self.lines.get((st, line), {}).get(period) if period else None

    def periods(self, st: str) -> list[str]:
        return sorted({p for (s, _), vals in self.lines.items() if s == st for p in vals})


def load(conn: sqlite3.Connection, symbol: str) -> Statements | None:
    """The latest known value of every line of `symbol`; None when nothing was ever stored for it."""
    try:
        rows = conn.execute(
            "SELECT statement, line_id, period, value FROM (SELECT statement, line_id, period, value, ROW_NUMBER() OVER "
            "(PARTITION BY statement, period, line_id ORDER BY fetch_id DESC) AS rn FROM fin_line WHERE symbol=?) WHERE rn=1",
            (symbol,)).fetchall()
        fetches = conn.execute(
            "SELECT statement, status, error_code, company_type, latest_period, retrieved_at, fetched_at FROM fin_fetch f WHERE "
            "symbol=? AND fetch_id=(SELECT MAX(fetch_id) FROM fin_fetch WHERE symbol=f.symbol AND statement=f.statement)",
            (symbol,)).fetchall()
        done = {st: (ct, lp, ra, fa) for st, ct, lp, ra, fa in conn.execute(
            "SELECT statement, company_type, latest_period, retrieved_at, fetched_at FROM fin_fetch f WHERE symbol=? AND "
            "status='done' AND fetch_id=(SELECT MAX(fetch_id) FROM fin_fetch WHERE symbol=f.symbol AND statement=f.statement "
            "AND status='done')", (symbol,))}
        seen = dict(conn.execute("SELECT period, MIN(first_seen_at) FROM fin_line WHERE symbol=? AND statement='IS' GROUP BY period",
                                 (symbol,)))
    except sqlite3.DatabaseError:
        return None
    if not rows and not fetches:
        return None
    lines: dict[tuple[str, str], dict[str, float | None]] = {}
    for st, line, period, value in rows:
        lines.setdefault((st, line), {})[period] = value
    meta = {st: {"company_type": ct, "latest_period": lp, "retrieved_at": ra, "fetched_at": fa} for st, (ct, lp, ra, fa) in done.items()}
    failed = {st: (code or status) for st, status, code, *_ in fetches if status != "done"}
    ctype = next((m["company_type"] for st in ("IS", "BS", "CF") if (m := meta.get(st)) and m["company_type"]), None)
    return Statements(symbol, lines, meta, ctype, failed, seen)


# ------------------------------------------------------------------------------------------------ periods
def _q(period: str) -> tuple[int, int] | None:
    try:
        y, q = period.split("-Q")
        return int(y), int(q)
    except (ValueError, AttributeError):
        return None


def shift(period: str, k: int) -> str | None:
    """The quarter `k` quarters before `period` ("2026-Q3", 4 -> "2025-Q3")."""
    yq = _q(period)
    if not yq:
        return None
    n = yq[0] * 4 + yq[1] - 1 - k
    return f"{n // 4}-Q{n % 4 + 1}"


def period_end(period: str) -> dt.date | None:
    yq = _q(period)
    if not yq:
        return None
    y, q = yq
    return dt.date(y, 12, 31) if q == 4 else dt.date(y, 3 * q + 1, 1) - dt.timedelta(days=1)


def label(period: str | None) -> str:
    yq = _q(period or "")
    return f"Q{yq[1]}/{yq[0]}" if yq else (period or "?")


# ------------------------------------------------------------------------------------------------ what was public on a day
def known_on(period: str, first_seen: str | None = None) -> str | None:
    """The day a quarter counts as public (YYYY-MM-DD). The source has no publication date, so this is an assumed lag; a
    quarter that ended after this tool began to collect is also never known before it was first seen."""
    end = period_end(period)
    if not end:
        return None
    day = (end + dt.timedelta(days=REPORT_LAG_DAYS[_q(period)[1]])).isoformat()
    return max(day, first_seen[:10]) if first_seen and end.isoformat() > COLLECTION_START else day


def known_quarter(fs: Statements, asof: str) -> str | None:
    """The newest quarter with a parent profit that was public on `asof`; None when there is none or it is too old."""
    for p in sorted(fs.lines.get(("IS", PARENT_PROFIT), {}), reverse=True):
        day = known_on(p, fs.first_seen.get(p))
        if day and day <= asof and fs.v("IS", PARENT_PROFIT, p) is not None:
            return p if (dt.date.fromisoformat(asof) - period_end(p)).days <= FACT_MAX_AGE_DAYS else None
    return None


def facts(fs: Statements, p: str, year: int) -> dict:
    """What the filter needs from quarter `p` (from `known_quarter`): type, period, np_ttm, equity, roe, f_pass and f_n (the
    seven F signals that hold and that can be computed), and mcap, mcap_year: the source's market value at the last year
    end before `year` that it has. Historical values are the source's latest restatement (PROXY_AVAILABILITY)."""
    def ttm(st, line, last):
        vals = [fs.v(st, line, shift(last, k)) for k in range(4)]
        return None if None in vals else sum(vals)

    def div(a, b):
        return None if a is None or not b or b <= 0 else a / b

    def rises(now, before):
        return None if now is None or before is None else now > before

    def bs(line, k=0):
        return fs.v("BS", line, shift(p, k))
    y1 = shift(p, 4)
    npat, npat1 = (ttm("IS", "IS_NET_PROFIT_AFTER_TAX", q) for q in (p, y1))
    cfo = ttm("CF", "CF_NET_CASH_FLOWS_FROM_OPERATING_ACTIVITIES", p)
    rev, rev1 = (ttm("IS", "IS_NET_REVENUE", q) for q in (p, y1))
    gross, gross1 = (ttm("IS", "IS_GROSS_PROFIT", q) for q in (p, y1))
    ta1, ta2 = bs("BS_TOTAL_ASSETS", 4), bs("BS_TOTAL_ASSETS", 8)                  # assets at the start of each 12 months
    signals = {"roa_positive": None if npat is None else npat > 0, "cfo_positive": None if cfo is None else cfo > 0,
               "roa_up": rises(div(npat, ta1), div(npat1, ta2)),
               "cfo_above_profit": rises(cfo, npat),
               "current_ratio_up": rises(div(bs("BS_SHORT_TERM_ASSETS"), bs("BS_SHORT_TERM_LIABILITIES")),
                                         div(bs("BS_SHORT_TERM_ASSETS", 4), bs("BS_SHORT_TERM_LIABILITIES", 4))),
               "gross_margin_up": rises(div(gross, rev), div(gross1, rev1)),
               "asset_turnover_up": rises(div(rev, ta1), div(rev1, ta2))}
    counted = [v for v in signals.values() if v is not None]
    np_ttm, eq = ttm("IS", PARENT_PROFIT, p), [bs("BS_EQUITY", k) for k in range(5)]
    caps = fs.lines.get(("RATIO_Y", "market_cap"), {})
    cap_year = next((y for y in (year - 1, year - 2) if caps.get(str(y))), None)
    return {"type": fs.company_type, "period": p, "np_ttm": np_ttm, "equity": eq[0],
            "roe": None if np_ttm is None or None in eq else div(np_ttm, sum(eq) / 5), "f_pass": sum(counted), "f_n": len(counted),
            "signals": signals, "mcap": caps.get(str(cap_year)) if cap_year else None, "mcap_year": cap_year}


# ------------------------------------------------------------------------------------------------ metrics
def _m(mid, value=None, unit="pct", period=None, reason=None, flags=()) -> dict:
    if value is None and reason is None:
        reason = "NO_DATA"
    return {"id": mid, "label": LABELS[mid], "value": value, "unit": unit, "period": period,
            "reason": None if value is not None else reason, "flags": list(flags)}


def _growth(cur, prior):
    if cur is None:
        return None, "MISSING_LINE"
    if prior is None:
        return None, "NO_PRIOR"
    if prior <= 0:
        return None, "NEG_BASE"
    return cur / prior - 1, None


def _ratio(num, den, neg_reason="NEG_BASE"):
    if num is None or den is None:
        return None, "MISSING_LINE"
    if den <= 0:
        return None, neg_reason
    return num / den, None


def metrics(fs: Statements, *, close_kvnd: float | None, rebased_on: str | None = None) -> list[dict]:
    """M01-M21 at the latest stored quarter. `close_kvnd`: the latest close (thousand VND); `rebased_on`: the date the price
    history was last replaced, if any."""
    fin = fs.company_type in FINANCIAL_TYPES
    rev_line = REVENUE.get(fs.company_type, "IS_NET_REVENUE")
    isp, bsp = fs.periods("IS"), fs.periods("BS")
    p, b = (isp[-1] if isp else None), (bsp[-1] if bsp else None)
    parent = "IS_PROFIT_AFTER_TAX_FOR_SHAREHOLDERS_OF_PARENT_COMPANY"

    def iv(line, period=p):
        return fs.v("IS", line, period)

    def bv(line, period=b):
        return fs.v("BS", line, period)

    def ttm(st, line, last):
        if not last:
            return None, "NO_DATA"
        vals = [fs.v(st, line, shift(last, k)) for k in range(4)]
        if all(x is None for x in vals) and (st, line) not in fs.lines:
            return None, "MISSING_LINE"
        if any(x is None for x in vals):
            return None, "INSUFFICIENT_QUARTERS"
        return sum(vals), None

    def avg5(line):
        vals = [fs.v("BS", line, shift(b, k)) for k in range(5)] if b else []
        if not vals or any(x is None for x in vals):
            return None
        return sum(vals) / 5

    out = []
    cur_rev, prior_rev = iv(rev_line), iv(rev_line, shift(p, 4) if p else None)
    v, r = _growth(cur_rev, prior_rev)
    out.append(_m("M01", v, period=p, reason=r if p else "NO_DATA"))
    cur_np, prior_np = iv(parent), iv(parent, shift(p, 4) if p else None)
    v, r = _growth(cur_np, prior_np)
    out.append(_m("M02", v, period=p, reason=r if p else "NO_DATA"))
    for mid, line, flags in (("M03", "IS_GROSS_PROFIT", ()), ("M04", "IS_OPERATING_PROFIT", ("NOT_EBIT",)), ("M05", parent, ())):
        if fin:
            out.append(_m(mid, period=p, reason="NOT_COMPUTABLE_SECTOR"))
            continue
        v, r = _ratio(iv(line), cur_rev)
        out.append(_m(mid, v, period=p, reason=r, flags=flags if v is not None else ()))
    np_ttm, r_np = ttm("IS", parent, p)
    eq_avg = avg5("BS_EQUITY")
    if np_ttm is None:
        out.append(_m("M06", period=p, reason=r_np))
    elif eq_avg is None:
        out.append(_m("M06", period=p, reason="INSUFFICIENT_QUARTERS" if b else "NO_DATA"))
    else:
        out.append(_m("M06", np_ttm / eq_avg if eq_avg > 0 else None, period=p, reason="NEG_EQUITY", flags=("BASIS_UNKNOWN",)))
    npat_ttm, r_npat = ttm("IS", "IS_NET_PROFIT_AFTER_TAX", p)
    ta_avg = avg5("BS_TOTAL_ASSETS")
    out.append(_m("M07", npat_ttm / ta_avg if npat_ttm is not None and ta_avg else None, period=p,
                  reason=r_npat if npat_ttm is None else "INSUFFICIENT_QUARTERS"))
    sa, sl = bv("BS_SHORT_TERM_ASSETS"), bv("BS_SHORT_TERM_LIABILITIES")
    if fin:
        out += [_m("M08", period=b, reason="NOT_COMPUTABLE_SECTOR"), _m("M09", period=b, reason="NOT_COMPUTABLE_SECTOR")]
    else:
        v, r = _ratio(sa, sl)
        out.append(_m("M08", v, "x", b, r))
        out.append(_m("M09", sa - sl if sa is not None and sl is not None else None, "vnd", b, "MISSING_LINE"))
    eq = bv("BS_EQUITY")
    v, r = _ratio(bv("BS_TOTAL_LIABILITIES"), eq, "NEG_EQUITY")
    out.append(_m("M10", v, "x", b, r))
    v, r = _growth(bv("BS_TOTAL_ASSETS"), bv("BS_TOTAL_ASSETS", shift(b, 4) if b else None))
    out.append(_m("M11", v, period=b, reason=r if b else "NO_DATA"))
    cf_ttm, r_cf = ttm("CF", "CF_NET_CASH_FLOWS_FROM_OPERATING_ACTIVITIES", p)
    if cf_ttm is None or np_ttm is None:
        out.append(_m("M12", period=p, reason=r_cf if cf_ttm is None else r_np))
    else:
        out.append(_m("M12", cf_ttm / np_ttm if np_ttm > 0 else None, "x", p, "NEG_BASE"))
    out.append(_m("M13", (npat_ttm - cf_ttm) / ta_avg if None not in (npat_ttm, cf_ttm, ta_avg) and ta_avg else None, period=p,
                  reason=r_npat or r_cf or "INSUFFICIENT_QUARTERS"))

    # EPS, shares, P/E, P/B: the latest date only (a historical P/E would mix adjusted prices with unadjusted EPS)
    eps_line = "IS_BASIC_EARNINGS_PER_SHARE"
    shares = {}
    for k in range(4):
        q = shift(p, k) if p else None
        e, n = iv(eps_line, q), iv(parent, q)
        if e is not None and n is not None and abs(e) >= 1:
            shares[q] = n / e
    eps, eps_flags, eps_reason = None, [], None
    eps_ttm, r_eps = ttm("IS", eps_line, p)
    if eps_ttm is not None:
        eps = eps_ttm
        if len(shares) == 4 and max(shares.values()) > min(shares.values()) * (1 + SHARE_DRIFT) and min(shares.values()) > 0 \
                and np_ttm is not None:
            eps, eps_flags = np_ttm / shares[p], ["SHARE_COUNT_CHANGED", "DERIVED"]
    else:
        years = sorted(fs.lines.get(("RATIO_Y", "eps"), {}).items())
        latest = next((v for _, v in reversed(years) if v is not None), None)
        # banks have no EPS line; FHSC sends the line for other companies but leaves every quarter blank
        blank = p is not None and all(iv(eps_line, shift(p, k)) is None for k in range(4))
        if latest is not None and (r_eps == "MISSING_LINE" or blank):
            eps, eps_flags = latest, ["SOURCE_ANNUAL"]
        else:
            eps_reason = r_eps
    out.append(_m("M14", eps, "vnd_ps", p, eps_reason, eps_flags))
    if eps is None:
        out.append(_m("M15", period=p, reason=eps_reason))
    elif close_kvnd is None:
        out.append(_m("M15", period=p, reason="NO_PRICE"))
    elif eps <= 0:
        out.append(_m("M15", period=p, reason="NOT_MEANINGFUL"))                         # A-F5-a
    else:
        end = period_end(p) if p else None
        ca = ["CA_AFTER_PERIOD"] if rebased_on and end and rebased_on > end.isoformat() else []
        out.append(_m("M15", close_kvnd * PRICE_UNIT / eps, "x", p, flags=ca + eps_flags))
    sh = shares.get(p) if p else None
    out.append(_m("M16", sh if sh and sh > 0 else None, "shares", p,
                  "NO_DATA" if not p else "MISSING_LINE" if iv(eps_line) is None else "NOT_MEANINGFUL", ("DERIVED",)))
    if not (sh and sh > 0):
        out.append(_m("M17", period=b, reason=out[-1]["reason"]))
    elif eq is None:
        out.append(_m("M17", period=b, reason="MISSING_LINE"))
    elif eq <= 0:
        out.append(_m("M17", period=b, reason="NEG_EQUITY"))
    elif close_kvnd is None:
        out.append(_m("M17", period=b, reason="NO_PRICE"))
    else:
        out.append(_m("M17", close_kvnd * PRICE_UNIT / (eq / sh), "x", b, flags=("BASIS_UNKNOWN", "DERIVED")))
    out += [_m(mid, reason="MISSING_LINE") for mid in ("M18", "M19", "M20")]
    dy = sorted((y, v) for y, v in fs.lines.get(("RATIO_Y", "dividend_yield"), {}).items() if v is not None)
    out.append(_m("M21", dy[-1][1] / 100 if dy else None, period=dy[-1][0] if dy else None,
                  reason="MISSING_LINE" if ("RATIO_Y", "dividend_yield") in fs.lines else "NO_DATA", flags=("SOURCE_YEAR_END",)))
    return out


def quarters(fs: Statements, n: int = QUARTERS_SHOWN) -> list[dict]:
    """Revenue (operating income for banks) and parent profit of the last `n` stored quarters, oldest first."""
    rev_line = REVENUE.get(fs.company_type, "IS_NET_REVENUE")
    return [{"period": q, "revenue": fs.v("IS", rev_line, q), "profit": fs.v("IS", "IS_PROFIT_AFTER_TAX_FOR_SHAREHOLDERS_OF_PARENT_COMPANY", q)}
            for q in fs.periods("IS")[-n:]]


def as_of(fs: Statements) -> tuple[str | None, str | None]:
    """(latest quarter, date it was read: YYYY-MM-DD)."""
    p = fs.periods("IS") or fs.periods("BS")
    got = (fs.meta.get("IS") or fs.meta.get("BS") or {}).get("retrieved_at") or (fs.meta.get("IS") or {}).get("fetched_at")
    return (p[-1] if p else None), (got[:10] if got else None)


# ------------------------------------------------------------------------------------------------ text
def fmt(m: dict) -> str:
    """A value as shown on the board and in `analyze`; a missing one is "—" with its reason, never 0 (A-F5-e)."""
    from ai_stock_scanner.analysis import commentary as cm
    v = m["value"]
    if v is None:
        return f"— ({REASON_TEXT.get(m['reason'], m['reason'])})"
    if m["unit"] == "pct":
        return cm.pct(v, 1, m["id"] in ("M01", "M02", "M11", "M13"))
    if m["unit"] == "x":
        return cm.num(v, 2) + "×"
    if m["unit"] == "vnd":
        return cm.bn(v) if v >= 0 else "-" + cm.bn(-v)
    if m["unit"] == "shares":
        return cm.num(v / 1e6, 1) + " triệu"
    return cm.vnd(v) + " đ"


def comments(fs: Statements, mets: list[dict], today: dt.date) -> list[dict]:
    """F01-F04: descriptive lines for the "Tài chính" block, made at view time (never stored, never ranked)."""
    from ai_stock_scanner.analysis import commentary as cm
    period, got = as_of(fs)
    by = {m["id"]: m for m in mets}
    out = []
    if period:
        out.append({"code": "F01", "text": f"Báo cáo tài chính mới nhất: kỳ {label(period)}, lấy ngày {cm.vn_date(got)}."})
    p = by["M02"]["period"]
    cur = fs.v("IS", "IS_PROFIT_AFTER_TAX_FOR_SHAREHOLDERS_OF_PARENT_COMPANY", p)
    prior = fs.v("IS", "IS_PROFIT_AFTER_TAX_FOR_SHAREHOLDERS_OF_PARENT_COMPANY", shift(p, 4) if p else None)
    if cur is not None and prior is not None:
        if prior <= 0 < cur:
            what = f"chuyển lãi ({cm.bn(cur)}, cùng kỳ lỗ {cm.bn(-prior) if prior < 0 else '0'})"
        elif prior > 0 >= cur:
            what = f"chuyển lỗ ({'-' + cm.bn(-cur) if cur < 0 else '0'}, cùng kỳ lãi {cm.bn(prior)})"
        elif prior <= 0 and cur <= 0:
            what = "vẫn lỗ như cùng kỳ"
        else:
            what = f"{'tăng' if cur >= prior else 'giảm'} {cm.pct(abs(cur / prior - 1), 1, False)} so với cùng kỳ"
        out.append({"code": "F02", "text": f"LN cổ đông mẹ {label(p)}: {what}."})
    eq = fs.v("BS", "BS_EQUITY", (fs.periods("BS") or [None])[-1])
    if eq is not None and eq < 0:
        out.append({"code": "F03", "text": f"Vốn chủ sở hữu âm cuối kỳ {label(fs.periods('BS')[-1])}."})
    end = period_end(period) if period else None
    if end and (today - end).days > STALE_DAYS:
        out.append({"code": "F04", "text": f"Kỳ mới nhất {label(period)} đã cách hơn {STALE_DAYS} ngày; có thể nguồn chưa có báo cáo mới hơn."})
    return out


def render_text(fs: Statements | None, mets: list[dict] | None, notes: list[dict]) -> str:
    """The TÀI CHÍNH section of `ai-scanner analyze`."""
    if fs is None:
        return "TÀI CHÍNH\n  Chưa có báo cáo tài chính. Chạy `ai-scanner fundamentals` (cần fundamentals.source và khóa của nguồn)."
    lines = ["TÀI CHÍNH  (mô tả, không dùng để xếp hạng; dữ liệu nguồn chỉ dùng cho chủ khóa)"]
    lines += [f"  {n['text']}" for n in notes]
    for m in mets or []:
        flags = "; ".join(FLAG_TEXT.get(f, f) for f in m["flags"]) if m["value"] is not None else ""
        lines.append(f"  {m['id']} {m['label']:<38} {fmt(m)}" + (f"  [{flags}]" if flags else ""))
    for st, code in fs.failed.items():
        lines.append(f"  Lần lấy gần nhất của báo cáo {STATEMENT_NAMES.get(st, st)} không thành công ({code}); số trên là của lần trước.")
    return "\n".join(lines)
