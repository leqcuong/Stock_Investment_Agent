"""Backtest of the candidate filter (spec v6 F19): replay past sessions through the functions of the daily run.

For every past session t the engine cuts the bars at t, applies the daily eligibility rules, features and market state, scores
the names with analysis/factors.py, and lets each variant pick its buy plans. A plan then buys at the open of t+1 when it is
at or below the plan's cap and sells at the open of t+11 (the frozen exit of plans/results.py). Fills are pessimistic:
  AT_CEILING        the entry open is at the ceiling: nobody sells, so no fill
  NOT_FILLED        the open is above the cap: the plan skips it
  FILLED            bought; a floor-locked or missing exit open moves the sale to the next session
  DELISTED          bought, and the stock stopped trading for good before it could be sold: half its last close (ADR-009)
  ENTRY_UNOBSERVED  no bar on t+1             NOT_MATURED  the exit is not in the data yet
A halted stock keeps its last price in the source with volume 0: such a bar is no trade, neither to buy nor to sell.
Known biases, repeated in every report: the sector codes and venues are today's; statements are the source's latest
restatement with an assumed publication lag; past turnover uses adjusted prices, so 2020-2022 looks less liquid than it was.
A delisted name's venue is unknown: it starts as HOSE and changes when its own past moves exceed that band.
Read-only on the market and statement files; `save` appends one backtest_run row and writes the trades to a JSON file.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
from bisect import bisect_left, bisect_right
from dataclasses import dataclass, field
from pathlib import Path

from ai_stock_scanner import __version__
from ai_stock_scanner.analysis import factors
from ai_stock_scanner.analysis import fundamentals as fu
from ai_stock_scanner.analysis.features import (JUMP_TOLERANCE, LOOKBACK_SESSIONS, MIN_TURNOVER_VND, PRICE_UNIT, RS_SESSIONS, Day,
                                               percentiles, rs_eligibility, stock_features, venue_sessions)
from ai_stock_scanner.analysis.market import market_state
from ai_stock_scanner.analysis.snapshot import _batch_filter
from ai_stock_scanner.market.rules import BAND, closed_at_ceiling, closed_at_floor
from ai_stock_scanner.plans.entry import entry_band
from ai_stock_scanner.storage.db import connect, init_database, utc_z
from ai_stock_scanner.storage.schema import SCANNER_MIGRATIONS

HOLD_SESSIONS = 10                # entry t+1, exit t+11
DELISTED_AFTER = 20               # its last trade ever is this many sessions back: treated as delisted
DELISTED_VALUE = 0.5
MIN_STATEMENTS = 0.8               # share of the names that must have statements before the filter is judged
VENUE_PROOF = 3                   # a delisted name needs this many moves beyond a band to be moved to a wider one


Variant = factors.Rule
TECH_RULES = tuple(x for x in factors.EXCLUSIONS if x[:2] not in ("X1", "X2"))
MAIN = {"rs20": Variant("rs20", (), (), False), "mf-v1": Variant("mf"), "mf-no-gate": Variant("mf", gate=False)}
ABLATION = {"mf-no-tech": Variant("mf", ("sector", "fin")), "mf-no-sector": Variant("mf", ("tech", "fin")),
            "mf-no-fin": Variant("mf", ("tech", "sector"), TECH_RULES),          # no statement is used at all (F19.9)
            "mf-no-exclusions": Variant("mf", exclude=()),
            "rs20-guarded": Variant("rs20", ()), "rs20-no-gate": Variant("rs20", (), gate=False)}
LIVE_VARIANT = next(k for k, v in (MAIN | ABLATION).items() if v == factors.LIVE)
WEEKLY = MAIN | {LIVE_VARIANT: factors.LIVE}      # what the scheduled run replays


class Series:
    """One stock's bars with what is needed to cut them at a session without copying the whole history."""

    def __init__(self, bars: list[Day], exchange: str, icb: str | None = None):
        self.raw, self.exchange, self.icb = bars, exchange, icb
        self.raw_d = [b.d for b in bars]
        self.px = [b for b in bars if b.close is not None and b.close > 0]
        self.px_d = [b.d for b in self.px]
        self.last_trade = max((b.d for b in self.px if b.volume), default="")
        self.liquid = [0]                         # running count of bars at or above the turnover gate
        for b in bars:
            self.liquid.append(self.liquid[-1] + ((b.close or 0) * (b.volume or 0) * PRICE_UNIT >= MIN_TURNOVER_VND))
        moves = [(b.d, abs(b.close / a.close - 1)) for a, b in zip(self.px, self.px[1:])]
        self.wider = {v: [d for d, x in moves if x > BAND[prev] + JUMP_TOLERANCE][VENUE_PROOF - 1:][:1]
                      for v, prev in (("UPCOM", "HNX"), ("HNX", "HOSE"))}

    def venue(self, asof: str) -> str:
        if self.exchange in BAND:
            return self.exchange
        return next((v for v in ("UPCOM", "HNX") if self.wider[v] and self.wider[v][0] <= asof), "HOSE")

    def traded(self, d: str) -> Day | None:
        """The bar of day `d` when shares changed hands at a known open, else None."""
        k = bisect_left(self.px_d, d)
        b = self.px[k] if k < len(self.px) and self.px_d[k] == d else None
        return b if b is not None and b.open and b.volume else None

    def close_at_year_end(self, year: int) -> float | None:
        k = bisect_right(self.px_d, f"{year}-12-31") - 1
        return self.px[k].close if k >= 0 and self.px_d[k] >= f"{year}-12-01" else None


@dataclass
class Data:
    dates: list[str]                              # VNINDEX sessions, oldest first
    index: list[Day]                              # the VNINDEX bars of those sessions
    stocks: dict[str, Series]
    statements: dict[str, fu.Statements] = field(default_factory=dict)
    closed: dict[str, set[str]] = field(default_factory=dict)       # venue -> index sessions without a trade on it
    _facts: dict = field(default_factory=dict)

    def facts(self, sym: str, asof: str) -> dict | None:
        """The public statement facts of `sym` on `asof`, with the adjusted close its market value refers to."""
        fs = self.statements.get(sym)
        q = fu.known_quarter(fs, asof) if fs else None
        if q is None:
            return None
        key = (sym, q, int(asof[:4]))
        if key not in self._facts:
            f = fu.facts(fs, q, key[2])
            self._facts[key] = f | {"ref_close": self.stocks[sym].close_at_year_end(f["mcap_year"]) if f["mcap_year"] else None}
        return self._facts[key]


def load(settings, symbols: list[str]) -> Data:
    """Bars and statements of `symbols` (ingest.fundamentals.ever_liquid gives the names a backtest can meet)."""
    conn = connect(settings.crawl_db, readonly=True)
    try:
        bf, bp = _batch_filter(conn)
        info = {s: (ex, icb) for s, ex, icb in conn.execute("SELECT symbol, exchange, icb_code_lv2 FROM symbols")}

        def bars(sym):
            return [Day(*r) for r in conn.execute(
                f"SELECT d,open,high,low,close,volume FROM daily_bars WHERE symbol=?{bf} ORDER BY d", (sym, *bp))]
        index = bars("VNINDEX")
        stocks = {s: Series(bars(s), info[s][0], info[s][1] or None) for s in symbols if s in info}
        closed = {}
        for v in BAND:
            traded = {d for (d,) in conn.execute("SELECT DISTINCT d FROM daily_bars JOIN symbols USING(symbol) WHERE exchange=? AND "
                                                 f"volume>0{bf}", (v, *bp))}
            closed[v] = {b.d for b in index if traded and b.d >= min(traded)} - traded
    finally:
        conn.close()
    statements = {}
    if settings.fundamentals_db.exists():
        conn = connect(settings.fundamentals_db, readonly=True)
        try:
            statements = {s: fs for s in stocks if (fs := fu.load(conn, s)) is not None and fs.lines}     # read but empty: none
        finally:
            conn.close()
    return Data([b.d for b in index], index, stocks, statements, closed)


# ------------------------------------------------------------------------------------------------ one session
@dataclass
class Session:
    asof: str
    state: str                                    # STRONGER | MIXED | WEAKER | UNKNOWN
    eligible: dict[str, dict]                     # symbol -> metrics, with rs20 and rs20_pct as the daily snapshot has them
    groups: dict[str, dict]                       # analysis.factors.group_scores


def session(data: Data, i: int, *, breadth_min: float, min_ranked: int) -> Session:
    """Everything the filter knows at the close of dates[i]; nothing after it is read."""
    asof, first = data.dates[i], data.dates[max(0, i - LOOKBACK_SESSIONS + 1)]
    bench = data.index[max(0, i - LOOKBACK_SESSIONS + 1):i + 1]
    index_close = {b.d: b.close for b in bench}
    windows = {v: venue_sessions([b.d for b in bench], data.closed.get(v, frozenset())) for v in BAND}
    elig, score = {}, {}
    for sym, s in data.stocks.items():
        k = bisect_right(s.raw_d, asof)
        venue = s.venue(asof)
        rs_dates = windows[venue]
        lo = bisect_left(s.raw_d, rs_dates[0])
        # a median of 20 at or above the gate needs 10 such bars: skips most names before the full eligibility check
        if k < RS_SESSIONS or s.raw_d[k - 1] != asof or s.liquid[k] - s.liquid[lo] < 10:
            continue
        reason, r20 = rs_eligibility(s.raw[lo:k], rs_dates, venue)
        if reason:
            continue
        m, _ = stock_features(s.px[bisect_left(s.px_d, first):bisect_right(s.px_d, asof)], venue)
        elig[sym] = m | {"exchange": venue, "icb": s.icb, "rs20": None, "rs20_pct": None}
        score[sym] = r20 - (index_close[asof] / index_close[rs_dates[0]] - 1)
    for sym, x in score.items():
        elig[sym]["rs20"] = round(x, 6)
    state = market_state(bench, list(elig.values()), breadth_min)["state"]
    if len(elig) < min_ranked:
        return Session(asof, state, elig, {})
    for sym, p in percentiles(score).items():
        elig[sym]["rs20_pct"] = round(p, 2)
    return Session(asof, state, elig, factors.group_scores(elig, {sym: data.facts(sym, asof) for sym in elig}))


def pick(ses: Session, v: Variant, max_plans: int, score: dict[str, float] | None = None) -> list[str]:
    """The names this variant would plan to buy after the session, best first. `score` replaces the rule's own score
    (backtest/ml.py); a name without one is not ranked."""
    if not ses.groups:
        return []
    if score is None:
        ranked = factors.rank(ses.eligible, ses.groups, v)
    else:
        ranked = {s: (score[s], p) for s, p in percentiles({s: x for s, x in score.items() if s in ses.eligible}).items()}
    return factors.select(ses.eligible, ses.groups, ranked, v.exclude)[:factors.plan_limit(ses.state, max_plans, v)]


# ------------------------------------------------------------------------------------------------ one trade
def trade(data: Data, sym: str, i: int) -> dict:
    """What a plan made at the close of dates[i] would have met. `gross` is exit over entry open, also for a name the plan
    could not buy, so the average of all eligible names can be taken; `path` is close over entry open from entry to exit."""
    s, dates = data.stocks[sym], data.dates
    out = {"symbol": sym, "signal": dates[i], "venue": s.venue(dates[i]), "icb": s.icb, "status": "NOT_MATURED",
           "entry": None, "exit": None, "open_entry": None, "open_exit": None, "gross": None, "path": None}
    if i + 1 + HOLD_SESSIONS >= len(dates):
        return out
    signal, eb = s.traded(dates[i]), s.traded(dates[i + 1])
    if eb is None:
        return out | {"status": "ENTRY_UNOBSERVED"}
    ref, oe = signal.close * PRICE_UNIT, eb.open * PRICE_UNIT
    status = ("AT_CEILING" if closed_at_ceiling(out["venue"], oe, ref)
              else "NOT_FILLED" if round(oe) > entry_band(out["venue"], round(ref))["entry_cap_vnd"] else "FILLED")
    path, prev, ox, x, due = [], signal.close, None, None, i + 1 + HOLD_SESSIONS
    for j in range(i + 1, len(dates)):
        b = s.traded(dates[j])
        if j >= due and b is not None and not closed_at_floor(out["venue"], b.open * PRICE_UNIT, prev * PRICE_UNIT):
            ox, x = b.open * PRICE_UNIT, dates[j]
            break
        prev = b.close if b is not None else prev
        path.append(round(prev * PRICE_UNIT / oe, 6))
        if j >= due and s.last_trade <= dates[j - DELISTED_AFTER]:
            ox, x = prev * PRICE_UNIT * DELISTED_VALUE, dates[j]
            status = "DELISTED" if status == "FILLED" else status
            break
    if ox is None:
        return out
    return out | {"status": status, "entry": dates[i + 1], "exit": x, "open_entry": round(oe, 2), "open_exit": round(ox, 2),
                  "gross": ox / oe - 1, "path": path}


# ------------------------------------------------------------------------------------------------ the whole period
@dataclass
class Result:
    dates: list[str]                              # the sessions replayed
    states: dict[str, str]
    eligible: dict[str, int]
    benchmark: dict[str, dict[str, float]]        # session -> venue -> mean gross return of every eligible name
    picks: dict[str, dict[str, list[str]]]        # variant -> session -> symbols
    trades: dict[tuple[str, str], dict]           # (session, symbol) -> trade
    index: dict[str, float | None] = field(default_factory=dict)     # session -> VNINDEX open t+1 to open t+11
    names: dict[str, list[str]] = field(default_factory=dict)        # session -> the eligible symbols (backtest/signals.py)


def run(data: Data, variants: dict[str, Variant], *, first: str, last: str, breadth_min: float = 0.5, min_ranked: int = 30,
        max_plans: int = 5, scores: dict[str, dict[str, dict[str, float]]] | None = None, progress=None) -> Result:
    """Replay the sessions first..last (both included when they are sessions with enough history). `scores`: variant -> session
    -> symbol -> a score that replaces the rule's own."""
    lo = max(bisect_left(data.dates, first), RS_SESSIONS - 1)
    span = range(lo, bisect_right(data.dates, last))
    res = Result([data.dates[i] for i in span], {}, {}, {}, {v: {} for v in variants}, {})
    for n, i in enumerate(span, 1):
        ses = session(data, i, breadth_min=breadth_min, min_ranked=min_ranked)
        day = ses.asof
        res.states[day], res.eligible[day], res.names[day] = ses.state, len(ses.eligible), list(ses.eligible)
        by: dict[str, list[float]] = {}
        done = {sym: trade(data, sym, i) for sym in ses.eligible}
        for t in done.values():
            if t["gross"] is not None:
                by.setdefault(t["venue"], []).append(t["gross"])
        x = i + 1 + HOLD_SESSIONS
        res.index[day] = data.index[x].open / data.index[i + 1].open - 1 if x < len(data.index) and data.index[i + 1].open else None
        res.benchmark[day] = {v: sum(x) / len(x) for v, x in by.items()}
        for name, v in variants.items():
            res.picks[name][day] = pick(ses, v, max_plans, scores[name].get(day, {}) if scores and name in scores else None)
            res.trades.update({(day, s): done[s] for s in res.picks[name][day]})
        if progress and n % 50 == 0:
            progress(n, len(span))
    return res


def save(settings, res: Result, summary: dict, variants: dict[str, Variant], *, data_to: str, now: dt.datetime) -> int:
    """Append the run to scanner.sqlite and write its picks and trades to data/backtests/<id>.json. Returns the id."""
    s = settings.sizing
    params = factors.parameters() | {
        "hold_sessions": HOLD_SESSIONS, "max_candidates": s.max_candidates, "breadth_min": settings.analysis.breadth_min,
        "min_ranked": settings.analysis.min_ranked, "fee_buy": s.fee_buy_rate, "fee_sell": s.fee_sell_rate, "tax": s.tax_rate}
    text = json.dumps(params, sort_keys=True)
    sha = hashlib.sha256(text.encode()).hexdigest()
    conn = init_database(settings.scanner_db, SCANNER_MIGRATIONS, db_kind="scanner", data_mode="real")
    try:
        conn.execute("BEGIN IMMEDIATE")
        try:
            def rules(p: dict) -> str:                       # the name of the live method changes no variant
                return json.dumps({k: x for k, x in p.items() if k != "method"}, sort_keys=True)
            tried = {(rules(json.loads(p)), v) for p, vs in conn.execute("SELECT params_json, variants_json FROM backtest_run") for v in json.loads(vs)}
            tried |= {(rules(json.loads(text)), v) for v in variants}
            bid = conn.execute("SELECT COALESCE(MAX(backtest_id), 0) + 1 FROM backtest_run").fetchone()[0]
            path = Path(settings.resolved_data_dir()) / "backtests" / f"{bid}.json"
            conn.execute("INSERT INTO backtest_run(backtest_id,created_at,method,variants_json,params_json,params_sha256,data_to,"
                         "first_session,last_session,n_tried,summary_json,detail_file,code_version) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                         (bid, utc_z(now), factors.METHOD, json.dumps(list(variants)), text, sha, data_to, res.dates[0], res.dates[-1],
                          len(tried), json.dumps(summary, ensure_ascii=False), f"backtests/{path.name}", __version__))
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps({"backtest_id": bid, "states": res.states, "eligible": res.eligible, "benchmark": res.benchmark,
                                        "picks": res.picks, "trades": list(res.trades.values())}, ensure_ascii=False), encoding="utf-8")
            conn.execute("COMMIT")
        except BaseException:
            conn.execute("ROLLBACK")
            raise
    finally:
        conn.close()
    return bid
