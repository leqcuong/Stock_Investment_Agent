"""The daily snapshot (spec v2 6.3): features, checklist, groups and commentary of every active stock, written by `run`.

Inputs are read-only: the crawl cache (market_daily.sqlite), the statements (fundamentals.sqlite) plus the holding statuses and
open buy plans the run has already computed. The result is stored append-only in scanner.sqlite (stock_snapshot, market_context) in the run's own
transaction, keyed by session and vintage. Screens and `ai-scanner analyze` read the latest snapshot and never
recompute, so what they show matches the digest.

Universe: ordinary 3-character tickers on HOSE, HNX and UPCoM with a bar in the 21 sessions up to the newest stock bar, plus every held
ticker, every ticker with an open buy plan and every watched ticker. Groups written here: holding_review, holding, setup,
candidate and near (the market scan, S9), signal (a price signal at the newest close, spec v7 F23: it describes and feeds nothing), watch_* (one per watchlist state, S8) and data.

Market scan (spec v2 F3, v6 F18): the eligible names are scored by the live rule of analysis/factors.py. "candidate" = ranked,
C1 and C2 met; "near" = ranked and exactly one short: the close below SMA20, or the percentile less than `near_pct_band`
points short (observational, never planned). A broken risk rule is a comment, not a reason to drop the name (ADR-014).
`max_plans`: how many candidates may become buy plans. `weak_market`: the plans carry a warning (the market gate only warns,
ADR-013). The scan status says whether the ranking can be used for buy plans:
STALE (prices behind the session), PARTIAL_RANKING (fewer than `coverage_min` of the liquid names priced on the session),
INSUFFICIENT_CROSS_SECTION (too few eligible names to rank), NO_CANDIDATES (a valid result) or OK. Liquid = 20-session
median turnover at the R06 gate, so names that simply did not trade do not count as missing data.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import sqlite3
from dataclasses import dataclass

from ai_stock_scanner.analysis import commentary as cm
from ai_stock_scanner.analysis import factors
from ai_stock_scanner.analysis import fundamentals as fu
from ai_stock_scanner.analysis import scorecard as sc
from ai_stock_scanner.analysis import signals as sg
from ai_stock_scanner.analysis import watchlist as wl
from ai_stock_scanner.analysis.features import (LOOKBACK_SESSIONS, MIN_TURNOVER_VND, ORDINARY_TICKER,
                                               RS_SESSIONS, Day, percentiles, rs_eligibility, stock_features, venue_sessions)
from ai_stock_scanner.analysis.market import (INDEX_STRIP, UNCLASSIFIED, day_breadth, index_strip, market_state, movers,
                                              sectors)
from ai_stock_scanner.holdings.ledger import ALARMS
from ai_stock_scanner.storage.db import connect, utc_z

VENUES = ("HOSE", "HNX", "UPCOM")
REBASE_NOTICE_DAYS = 30           # a replaced price history is pointed out for this many calendar days
KEEP_SIGNALS = 5                  # the latest signals stored with a name
BAD_DATA = ("INCOHERENT_OHLC", "JUMP_BEYOND_BAND")


@dataclass
class Snapshot:
    session: str                  # the session the data should reach (expected session)
    asof: str | None              # the newest VNINDEX session on or before it
    status: str                   # OK | NO_INDEX | EMPTY
    rows: list[dict]              # symbol, metrics, criteria, groups, comments
    market: dict                  # state, breadth, strip, sectors
    counts: dict
    watch: dict | None = None     # ticker -> watchlist state (analysis/watchlist.py)

    @property
    def signature(self) -> str | None:
        """Hash of everything stored; the run uses it to tell new data from a replay. None when there is no data."""
        if self.status == "EMPTY":
            return None
        return hashlib.sha256(json.dumps([self.asof, self.rows, self.market], sort_keys=True).encode()).hexdigest()


# ------------------------------------------------------------------------------------------------ loading (read-only)
def _has_table(conn, name: str) -> bool:
    return conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)).fetchone() is not None


def _batch_filter(conn) -> tuple[str, tuple]:
    """The crawl cache's current batch (meta.daily_batch), as an SQL filter; none when the cache has no meta table."""
    batch = None
    if _has_table(conn, "meta"):
        row = conn.execute("SELECT value FROM meta WHERE key='daily_batch'").fetchone()
        batch = row[0] if row else None
    return (" AND batch=?", (batch,)) if batch else ("", ())


def bars_for(conn: sqlite3.Connection, symbol: str) -> list[Day]:
    """Every stored bar of one symbol, oldest first (the chart)."""
    bf, bp = _batch_filter(conn)
    return [Day(*r) for r in conn.execute(f"SELECT d,open,high,low,close,volume FROM daily_bars WHERE symbol=?{bf} ORDER BY d",
                                          (symbol, *bp))]


def load_window(conn: sqlite3.Connection, session: str) -> tuple[list[str], dict[str, list[Day]], dict[str, dict]]:
    """(index sessions up to `session`, newest last; bars per symbol over them; symbol info)."""
    bf, bp = _batch_filter(conn)
    dates = [r[0] for r in conn.execute(f"SELECT d FROM daily_bars WHERE symbol='VNINDEX' AND d<=?{bf} ORDER BY d DESC LIMIT ?",
                                        (session, *bp, LOOKBACK_SESSIONS))][::-1]
    cur = conn.execute("SELECT * FROM symbols")
    cols = [c[0] for c in cur.description]
    info = {r[0]: dict(zip(cols, r)) for r in cur}
    if not dates:
        return [], {}, info
    days: dict[str, list[Day]] = {}
    for r in conn.execute(f"SELECT symbol,d,open,high,low,close,volume FROM daily_bars WHERE d>=? AND d<=?{bf} ORDER BY symbol,d",
                          (dates[0], dates[-1], *bp)):
        days.setdefault(r[0], []).append(Day(*r[1:]))
    return dates, days, info


def market_history(conn: sqlite3.Connection, asof: str, symbols, sessions: int, breadth_sessions: int) -> dict:
    """The market page's charts, from the stored bars up to `asof`: the last `sessions` days of every index, and per session how
    many of `symbols` (always the same names) closed up, unchanged and down."""
    index = {s: [x for x in bars_for(conn, s) if x.d <= asof][-sessions:] for s in INDEX_STRIP}
    dates = [x.d for x in index["VNINDEX"][-breadth_sessions - 1:]]
    names, bf, bp = sorted(symbols), *_batch_filter(conn)
    count = {d: [0, 0, 0] for d in dates[1:]}
    last: dict[str, float] = {}
    for s, d, close in conn.execute(f"SELECT symbol,d,close FROM daily_bars WHERE symbol IN ({','.join('?' * len(names))}) AND d BETWEEN ? AND ?"
                                    f" AND close>0{bf} ORDER BY symbol,d", (*names, dates[0], dates[-1], *bp)) if dates else ():
        if s in last and d in count:
            count[d][0 if close > last[s] else 2 if close < last[s] else 1] += 1
        last[s] = close
    return {"index": index, "breadth": [(d, *n) for d, n in count.items() if any(n)]}


def rebase_dates(conn: sqlite3.Connection) -> dict[str, str]:
    """Symbol: the last date its stored history was replaced (`refresh --rebase`)."""
    if not _has_table(conn, "crawl_job"):
        return {}
    rows = conn.execute("SELECT symbol, MAX(substr(requested_at,1,10)) FROM crawl_job WHERE kind='rebase' AND status='done' "
                        "GROUP BY symbol").fetchall()
    return {s: d for s, d in rows if d}


def statements(settings, symbol: str, close: float | None) -> tuple[fu.Statements, list[dict]] | None:
    """(statements, metrics at `close` in thousand VND) of one company as stored on disk; None when it has none."""
    if not settings.fundamentals_db.exists():
        return None
    conn = connect(settings.fundamentals_db, readonly=True)
    try:
        fs = fu.load(conn, symbol)
    finally:
        conn.close()
    if fs is None:
        return None
    rebased = None
    if settings.crawl_db.exists():
        crawl = connect(settings.crawl_db, readonly=True)
        try:
            rebased = rebase_dates(crawl).get(symbol)
        finally:
            crawl.close()
    return fs, fu.metrics(fs, close_kvnd=close, rebased_on=rebased)


def recent_rebases(conn: sqlite3.Connection, asof: str) -> dict[str, str]:
    """Symbols whose stored history was replaced within REBASE_NOTICE_DAYS of `asof`: date."""
    since = (dt.date.fromisoformat(asof) - dt.timedelta(days=REBASE_NOTICE_DAYS)).isoformat()
    return {s: d for s, d in rebase_dates(conn).items() if d >= since}


# ------------------------------------------------------------------------------------------------ building
def thresholds(settings) -> dict:
    a = settings.analysis
    return {"near_stop_pct": a.near_stop_pct, "atr_lo": settings.sizing.stop_min_pct, "atr_hi": settings.sizing.stop_max_pct,
            "min_turnover_vnd": MIN_TURNOVER_VND, "min_ranked": a.min_ranked, "pct_min": factors.PCT_MIN, "max_candidates": settings.sizing.max_candidates,
            "breadth_min": a.breadth_min, "sector_min_names": a.sector_min_names, "coverage_min": a.coverage_min,
            "near_pct_band": a.near_pct_band}


def scan_status(liquid: list[dict], *, asof: str, session: str, eligible: int, ranked: int, candidates: int, near: int,
                coverage_min: float) -> dict:
    """Whether today's ranking may feed buy plans, with the exact counts behind the answer."""
    covered = sum(1 for m in liquid if m.get("d") == asof)
    coverage = covered / len(liquid) if liquid else 0.0
    status = ("STALE" if asof < session else "PARTIAL_RANKING" if coverage < coverage_min
              else "INSUFFICIENT_CROSS_SECTION" if not ranked else "OK" if candidates else "NO_CANDIDATES")
    return {"status": status, "asof": asof, "liquid": len(liquid), "covered": covered, "coverage": round(coverage, 4),
            "coverage_min": coverage_min, "eligible": eligible, "ranked": ranked, "candidates": candidates, "near": near}


def build(conn: sqlite3.Connection, *, session: str, t: dict, statuses=(), setups=(), rebased: dict | None = None,
          watch=(), watch_prev: dict | None = None, facts=None) -> Snapshot:
    """`watch`: watched tickers; `watch_prev`: their state in the previous session (watchlist_state_log); `facts`:
    (symbol, session) -> public statement facts (`statement_facts`), None when there are no statements."""
    holding = {s["ticker"]: s for s in statuses}
    plans = {p["ticker"]: p for p in setups}
    dates, days, info = load_window(conn, session)
    if not dates:
        return Snapshot(session, None, "NO_INDEX", [], {"state": "UNKNOWN"}, {"rows": 0, "eligible": 0, "ranked": 0})
    asof = dates[-1]
    rebased = rebased if rebased is not None else recent_rebases(conn, asof)

    def ordinary(sym):
        return (info.get(sym) or {}).get("exchange") in VENUES and bool(ORDINARY_TICKER.match(sym))
    # Active = a bar in the 21 sessions up to the newest stock bar (not the newest index bar): when only the index is
    # fresh, the stocks stay on the board, behind and unranked, instead of vanishing.
    last = {s: days[s][-1].d for s in info if ordinary(s) and days.get(s)}
    upto = [d for d in dates if d <= max(last.values())][-RS_SESSIONS:] if last else []
    active = {s for s, d in last.items() if upto and d >= upto[0]}
    traded = {v: {x.d for s, i in info.items() if i.get("exchange") == v for x in days.get(s, []) if x.volume} for v in VENUES}
    windows = {v: venue_sessions(dates, set(dates) - traded[v]) for v in VENUES}
    index_close = {x.d: x.close for x in days.get("VNINDEX", [])}
    metrics, scores = {}, {}
    for sym in sorted(active | set(holding) | set(plans) | set(watch)):
        si = info.get(sym) or {}
        raw = days.get(sym, [])
        priced = [x for x in raw if x.close is not None and x.close > 0]
        m, missing = stock_features(priced, si.get("exchange"))
        if not ordinary(sym):
            reason, r20 = "NOT_IN_UNIVERSE", None
        elif len(windows[si["exchange"]]) < RS_SESSIONS:
            reason, r20 = "MISSING_SESSIONS", None
        else:
            reason, r20 = rs_eligibility(raw, windows[si["exchange"]], si["exchange"])
        m.update(exchange=si.get("exchange"), name=si.get("organ_name"), icb=si.get("icb_code_lv2") or None,
                 rs_reason=reason, rs20=None, rs20_pct=None, score=None, score_pct=None, risks=None, missing=missing,
                 signals=sg.marks(priced)[-KEEP_SIGNALS:])
        if reason is None:                                              # unrounded, so ties are decided on the exact values
            scores[sym] = r20 - (index_close[asof] / index_close[windows[si["exchange"]][0]] - 1)
        metrics[sym] = m
    bench = days.get("VNINDEX", [])
    for s, v in scores.items():
        metrics[s]["rs20"] = round(v, 6)
    if len(scores) >= t["min_ranked"]:
        for s, p in percentiles(scores).items():
            metrics[s]["rs20_pct"] = round(p, 2)
        elig = {s: metrics[s] for s in scores}
        parts = factors.group_scores(elig, {s: facts(s, asof) if facts else None for s in scores})
        for s, (score, p) in factors.rank(elig, parts).items():
            g = parts[s]
            metrics[s].update(score=score, score_pct=p, flags=g["flags"], risks=g["excluded"])
    eligible = [metrics[s] for s in scores]
    market = market_state(bench, eligible, t["breadth_min"])
    ctx_market = dict(market)
    market["strip"] = index_strip({k: days.get(k, []) for k in INDEX_STRIP})
    market["sectors"] = sectors(eligible, t["sector_min_names"])
    on_board = {s: metrics[s] for s in active}
    market["day"] = day_breadth(list(on_board.values()), asof)
    market["movers"] = movers(on_board, asof, t["min_turnover_vnd"])

    rows, wstates = [], {}
    for sym, m in metrics.items():
        h, p = holding.get(sym), plans.get(sym)
        crit = cm.checklist(cm.Ctx(m, h, p, ctx_market, rebased.get(sym), session, t))
        w = None
        if sym in watch:
            w = wstates[sym] = wl.assess({"metrics": m, "criteria": crit}, prev_session_state=(watch_prev or {}).get(sym),
                                         held=bool(h and h.get("quantity")), expected=session)
        ctx = cm.Ctx(m, h, p, ctx_market, rebased.get(sym), session, t, w)
        groups = []
        if h and h.get("state") in ALARMS:
            groups.append("holding_review")
        if h:
            groups.append("holding")
        if p:
            groups.append("setup")
        if m["signals"] and m["signals"][-1]["d"] == asof:                      # a name with older prices has no signal today
            groups.append("signal")
        if m["score_pct"] is not None:
            ok = {x["id"]: x["ok"] for x in crit}
            short = [k for k in ("C1", "C2") if ok[k] is False]
            if not short:
                groups.append("candidate")
            elif len(short) == 1 and (short != ["C2"] or m["score_pct"] >= t["pct_min"] - t["near_pct_band"]):
                groups.append("near")
        if w:
            groups.append(wl.GROUP[w["state"]])
        if sym in rebased or m.get("d") is None or m["d"] < asof or m["rs_reason"] in BAD_DATA:
            groups.append("data")
        rows.append({"symbol": sym, "metrics": m, "criteria": crit, "groups": groups, "comments": cm.comments(ctx)})
    counts = {"rows": len(rows), "active": len(active), "eligible": len(scores),
              "ranked": sum(1 for m in metrics.values() if m["score_pct"] is not None),
              "behind_asof": sum(1 for m in metrics.values() if m.get("d") is None or m["d"] < asof)}
    market["scan"] = scan_status([metrics[s] for s in active if (metrics[s].get("turnover20_vnd") or 0) >= t["min_turnover_vnd"]],
                                 asof=asof, session=session, eligible=len(scores), ranked=counts["ranked"],
                                 candidates=sum("candidate" in r["groups"] for r in rows),
                                 near=sum("near" in r["groups"] for r in rows), coverage_min=t["coverage_min"])
    market["scan"].update(method=factors.METHOD, max_plans=factors.plan_limit(market["state"], t["max_candidates"]),
                          weak_market=factors.MAX_PLANS[market["state"]] == 0,
                          no_statements=sum("FIN_UNKNOWN" in metrics[s].get("flags", ()) for s in scores))
    return Snapshot(session, asof, "OK", rows, market, counts, wstates)


def statement_facts(crawl: sqlite3.Connection, fin: sqlite3.Connection):
    """(symbol, session) -> what the filter may know from the statements that day, with the adjusted close of the year end
    its market value belongs to. None when no quarter was public or recent enough."""
    bf, bp = _batch_filter(crawl)

    def get(symbol: str, asof: str) -> dict | None:
        fs = fu.load(fin, symbol)
        q = fu.known_quarter(fs, asof) if fs else None
        if q is None:
            return None
        f = fu.facts(fs, q, int(asof[:4]))
        ref = crawl.execute(f"SELECT close FROM daily_bars WHERE symbol=? AND d BETWEEN ? AND ? AND close>0{bf} ORDER BY d DESC LIMIT 1",
                            (symbol, f"{f['mcap_year']}-12-01", f"{f['mcap_year']}-12-31", *bp)).fetchone() if f["mcap_year"] else None
        return f | {"ref_close": ref[0] if ref else None}
    return get


def _valuations(fin: sqlite3.Connection, rows: list[dict], asof: str, facts) -> dict:
    """The sector medians the statement score compares with (analysis/scorecard.py). A bank's market value is the source's last
    year-end value moved by the adjusted price since, as in analysis/factors.py: the source has no share count for banks."""
    names = []
    for r in rows:
        m = r["metrics"]
        fs = fu.load(fin, r["symbol"]) if m.get("close") else None
        if fs is None or not fs.lines:
            continue
        x = {"symbol": r["symbol"], "icb": m["icb"], "type": fs.company_type, "pe": None, "pb": None}
        if fs.company_type == "bank":
            f = facts(r["symbol"], asof) or {}
            if all((f.get(k) or 0) > 0 for k in ("mcap", "ref_close", "equity")):
                x["pb"] = f["mcap"] * m["close"] / f["ref_close"] / f["equity"]
        else:
            x["pe"] = next(y["value"] for y in fu.metrics(fs, close_kvnd=m["close"]) if y["id"] == "M15")
        names.append(x)
    return sc.valuations(names)


def _world(path) -> dict | None:
    """Foreign flow and the world figures (scripts/context/fetch.py) without the time they were read, so that reading the same figures again is not new data."""
    try:
        d = json.loads(path.read_text(encoding="utf-8"))
        return {"foreign": d["foreign"], "items": d["items"]}
    except (OSError, ValueError, KeyError, TypeError):
        return None


def build_snapshot(settings, *, session: str, statuses=(), setups=(), watch=(), watch_prev: dict | None = None) -> Snapshot:
    if not settings.crawl_db.exists():
        return Snapshot(session, None, "EMPTY", [], {"state": "UNKNOWN"}, {"rows": 0, "eligible": 0, "ranked": 0})
    conn = connect(settings.crawl_db, readonly=True)
    fin = connect(settings.fundamentals_db, readonly=True) if settings.fundamentals_db.exists() else None
    try:
        facts = statement_facts(conn, fin) if fin else None
        snap = build(conn, session=session, t=thresholds(settings), statuses=statuses, setups=setups, watch=watch, watch_prev=watch_prev, facts=facts)
        if fin and snap.asof:
            snap.market["valuation"] = _valuations(fin, snap.rows, snap.asof, facts)
        snap.market["world"] = _world(settings.world_file)
        return snap
    finally:
        conn.close()
        if fin:
            fin.close()


# ------------------------------------------------------------------------------------------------ storage
def write_snapshot(conn: sqlite3.Connection, snap: Snapshot, *, run_id: int, vintage: int, now: dt.datetime) -> None:
    """Inside the caller's transaction. Append-only: a session's new vintage is a new set of rows."""
    conn.execute("INSERT INTO market_context(session_date,vintage_seq,run_id,asof,status,state,payload_json,created_at) "
                 "VALUES(?,?,?,?,?,?,?,?)",
                 (snap.session, vintage, run_id, snap.asof, snap.status, snap.market.get("state", "UNKNOWN"),
                  json.dumps({"market": snap.market, "counts": snap.counts}, ensure_ascii=False), utc_z(now)))
    conn.executemany("INSERT INTO stock_snapshot(session_date,vintage_seq,symbol,run_id,metrics_json,criteria_json,groups_json,"
                     "comment_codes_json) VALUES(?,?,?,?,?,?,?,?)",
                     [(snap.session, vintage, r["symbol"], run_id, json.dumps(r["metrics"], ensure_ascii=False),
                       json.dumps(r["criteria"], ensure_ascii=False), json.dumps(r["groups"]),
                       json.dumps(r["comments"], ensure_ascii=False)) for r in snap.rows])


def latest_context(conn: sqlite3.Connection) -> dict | None:
    try:
        r = conn.execute("SELECT session_date, vintage_seq, run_id, asof, status, state, payload_json FROM market_context "
                         "ORDER BY session_date DESC, vintage_seq DESC LIMIT 1").fetchone()
    except sqlite3.DatabaseError:                    # scanner.sqlite older than this slice
        return None
    if not r:
        return None
    return {"session": r[0], "vintage": r[1], "run_id": r[2], "asof": r[3], "status": r[4], "state": r[5], **json.loads(r[6])}


def stock_row(conn: sqlite3.Connection, symbol: str, context: dict | None = None) -> dict | None:
    """The stock's row in the latest snapshot (None if the snapshot does not cover it)."""
    context = context or latest_context(conn)
    if not context:
        return None
    r = conn.execute("SELECT metrics_json, criteria_json, groups_json, comment_codes_json FROM stock_snapshot "
                     "WHERE session_date=? AND vintage_seq=? AND symbol=?",
                     (context["session"], context["vintage"], symbol.upper())).fetchone()
    if not r:
        return None
    return {"symbol": symbol.upper(), "session": context["session"], "vintage": context["vintage"],
            "metrics": json.loads(r[0]), "criteria": json.loads(r[1]), "groups": json.loads(r[2]), "comments": json.loads(r[3])}


def group_counts(conn: sqlite3.Connection, context: dict) -> dict[str, int]:
    """Rows per group in a snapshot, plus "all"."""
    out = {"all": 0}
    for (g,) in conn.execute("SELECT groups_json FROM stock_snapshot WHERE session_date=? AND vintage_seq=?",
                             (context["session"], context["vintage"])):
        out["all"] += 1
        for x in json.loads(g):
            out[x] = out.get(x, 0) + 1
    return out


def _rows(conn: sqlite3.Connection, context: dict, where: str = "", args: tuple = ()) -> list[dict]:
    q = ("SELECT symbol, metrics_json, criteria_json, groups_json, comment_codes_json FROM stock_snapshot "
         f"WHERE session_date=? AND vintage_seq=?{where} ORDER BY symbol")
    return [{"symbol": r[0], "metrics": json.loads(r[1]), "criteria": json.loads(r[2]), "groups": json.loads(r[3]),
             "comments": json.loads(r[4])} for r in conn.execute(q, (context["session"], context["vintage"], *args))]


def group_rows(conn: sqlite3.Connection, context: dict, group: str) -> list[dict]:
    """The rows of one group ("all" for every row), with metrics, criteria and comments."""
    if group == "all":
        return _rows(conn, context)
    return _rows(conn, context, " AND EXISTS(SELECT 1 FROM json_each(groups_json) WHERE value=?)", (group,))


def priced_rows(conn: sqlite3.Connection, context: dict) -> list[dict]:
    """The rows with a price and a previous close on the snapshot's newest session: the names `day_breadth` counts."""
    return _rows(conn, context, " AND json_extract(metrics_json,'$.d')=? AND json_extract(metrics_json,'$.chg_1d') IS NOT NULL", (context["asof"],))


def sector_rows(conn: sqlite3.Connection, context: dict, icb: str) -> list[dict]:
    """The RS20-eligible rows of one ICB level-2 code (or UNCLASSIFIED): the names the sector table counts."""
    return _rows(conn, context, " AND json_extract(metrics_json,'$.rs_reason') IS NULL "
                 f"AND IFNULL(json_extract(metrics_json,'$.icb'),'{UNCLASSIFIED}')=?", (icb,))
