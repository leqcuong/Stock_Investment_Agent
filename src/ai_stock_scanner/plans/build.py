"""Turn baseline scan candidates into buy plans: entry band, default stop, time exit, sizing, evidence. Saves them to
scanner.sqlite only when the inputs are current. A stale or mismatched scan is shown as a preview and never saved
(STALE_INPUT: an old ranking must not read like tomorrow's setup).

Candidates come from either the daily snapshot (`run`, S9) or a CSV written by scripts/scan/rs20_scan.py in the vnstock
environment (`buy scan`). Both go through `build_from_candidates`. Nothing here fetches data or places an order.
"""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from pathlib import Path

from ai_stock_scanner.analysis.features import PRICE_UNIT
from ai_stock_scanner.config import Settings
from ai_stock_scanner.holdings.ledger import replay
from ai_stock_scanner.holdings.commands import load_trades
from ai_stock_scanner.holdings.monitor import load_plans as load_holding_plans
from ai_stock_scanner.holdings.monitor import monitor_holdings
from ai_stock_scanner.holdings.settlement import session_after, sessions_held
from ai_stock_scanner.ingest.sessions import closed_dates, expected_session, freshness_report
from ai_stock_scanner.market.rules import closed_at_ceiling
from ai_stock_scanner.plans import entry as en
from ai_stock_scanner.plans import sizing_inputs as si
from ai_stock_scanner.plans import store
from ai_stock_scanner.sizing import engine as eng
from ai_stock_scanner.storage.db import connect, init_database
from ai_stock_scanner.storage.schema import SCANNER_MIGRATIONS


@dataclass
class BuildResult:
    signal_session: str | None
    expected_session: str
    stale: bool
    stale_reasons: list[str]
    plans: list[dict] = field(default_factory=list)
    saved: dict[str, str] = field(default_factory=dict)       # ticker -> created | revised | unchanged
    candidates_in_file: int = 0
    notes: list[str] = field(default_factory=list)


def assumption_notes(settings: Settings) -> list[str]:
    s = settings.sizing
    return [f"Costs are PLACEHOLDERS: buy fee {s.fee_buy_rate:.3%}, sell fee {s.fee_sell_rate:.3%}, sale tax {s.tax_rate:.3%} of value "
            "(broker tariff not entered; sale-tax rule not verified). Sizes move if the real costs differ.",
            "Drawdown multiplier is fixed at 1: the app has no equity history, so the 4%/6% drawdown brake is NOT active.",
            "Cash is taken as fully settled and spendable; unsettled sale proceeds are ignored (this can only lower the size).",
            "No pending broker orders are assumed: day orders do not carry over. Earlier plans in the same list are reserved in rank order.",
            "The theme limit uses the vendor ICB level-2 code as the sector proxy."]


def build_plans(settings: Settings, csv_path: Path, now: dt.datetime, *, save: bool = True) -> BuildResult:
    sig = en.signal_date_from_name(csv_path)
    if sig is None:
        raise en.ScanFileError(f"{csv_path.name}: the file name must end with _YYYY-MM-DD.csv (the signal session)")
    return build_from_candidates(settings, sig, en.read_scan_csv(csv_path), now, save=save)


def build_from_candidates(settings: Settings, sig: str, all_cands: list[en.Candidate], now: dt.datetime, *, save: bool = True,
                          statuses: list[dict] | None = None) -> BuildResult:
    """`sig`: the signal session of the ranking. `statuses`: holding statuses already computed by the caller."""
    closed = closed_dates(settings.scanner_db)
    asof = expected_session(now, closed)
    sig_date = dt.date.fromisoformat(sig)
    fresh = freshness_report(settings.crawl_db, now, closed).as_dict() if settings.crawl_db.exists() else {"status": "EMPTY"}
    reasons = []
    if sig_date != asof:
        reasons.append(f"the scan is for {sig} but the latest expected session is {asof}")
    if fresh.get("status") != "FRESH":
        reasons.append(f"local price data is {fresh.get('status', 'EMPTY').lower()} (latest bar {fresh.get('latest_bar')})")
    out = BuildResult(sig, asof.isoformat(), bool(reasons), reasons)

    picked = en.pick(all_cands, settings.sizing)
    out.candidates_in_file = len(all_cands)
    if not picked:
        out.notes.append("No candidate passes the baseline rule (percentile and trend). An empty list says nothing about the market.")
        return out

    entry_session = session_after(sig_date, 1, closed).date
    n_exit = settings.sell_rules.time_exit_sessions
    time_exit = session_after(entry_session, n_exit, closed).date
    crawl = connect(settings.crawl_db, readonly=True) if settings.crawl_db.exists() else None
    app = connect(settings.app_state_db, readonly=True) if settings.app_state_db.exists() else None
    try:
        idx_sigma = si.sigma20(si.load_series(crawl, si.INDEX)) if crawl is not None else None
        account = None
        if app is not None:
            book, hplans = replay(load_trades(app)), load_holding_plans(app)
        else:
            book, hplans = {}, {}
        if statuses is None:
            statuses = [s.as_dict() for s in monitor_holdings(settings, now).statuses]
        today = now.astimezone(dt.timezone(dt.timedelta(hours=7))).date()
        account = si.build_account(settings, today=today, asof=asof, book=book, holding_plans=hplans, statuses=statuses,
                                   crawl=crawl, closed=closed, index_sigma=idx_sigma)
        cfg = si.engine_config(settings.sizing)
        eng_plans, mkts, rows = [], {}, []
        for c in picked:
            band = en.entry_band(c.exchange, c.close_vnd)
            stop, stop_pct = en.default_stop(c.exchange, band["entry_cap_vnd"], c.natr14, settings.sizing)
            series = si.load_series(crawl, c.symbol) if crawl is not None else []
            last = series[-1][0] if series else None
            # Age is measured to the signal session: the plan describes the setup as of its scan. A scan that is itself
            # old is flagged separately (STALE_INPUT) and never saved, so the age of the scan is not counted twice.
            price_age = sessions_held(dt.date.fromisoformat(last), sig_date, closed) if last and dt.date.fromisoformat(last) < sig_date else (0 if last else 99)
            s_eff, s_note = si.effective_sigma(si.sigma20(series), idx_sigma)
            venue = c.exchange if c.exchange in eng.BAND else "HOSE"
            icb = crawl.execute("SELECT icb_code_lv2 FROM symbols WHERE symbol=?", (c.symbol,)).fetchone() if crawl is not None else None
            ep = eng.Plan(sym=c.symbol, exchange=venue, entry_ref=band["entry_cap_vnd"], stop=stop, price_basis="RAW_ESTIMATED",
                          price_age=price_age, themes=(icb[0],) if icb and icb[0] else None, sigma20=s_eff)
            eng_plans.append(ep)
            mkts[c.symbol] = eng.Market(median20_volume=si.median20_volume(series))
            rows.append((c, band, stop, stop_pct, ep, s_eff, s_note, price_age, series))
        personal = si.size_all(eng_plans, mkts, account, cfg)
        for (c, band, stop, stop_pct, ep, s_eff, s_note, price_age, series), pers in zip(rows, personal):
            prev = [x for x in series if x[0] < sig][-1:]
            at_ceiling = bool(prev) and closed_at_ceiling(c.exchange, c.close_vnd, round(prev[0][1] * PRICE_UNIT))
            sizing = {"personal": pers,
                      "hypothetical": si.hypothetical_ladder(ep, mkts[c.symbol], cfg, settings.sizing.reference_equities_vnd),
                      "sigma_eff": None if s_eff is None else str(s_eff), "sigma_note": s_note, "price_age_sessions": price_age,
                      "account": {"equity_set": account is not None, "as_of": str(settings.account.as_of or ""),
                                  "equity_vnd": settings.account.equity_vnd, "cash_vnd": settings.account.cash_vnd,
                                  "debt_vnd": settings.account.debt_vnd},
                      "limits": settings.sizing.model_dump(mode="json"), "assumptions": assumption_notes(settings),
                      "engine": "sizing_ref (R10 4.1)"}
            out.plans.append({
                "ticker": c.symbol, "signal_session": sig, "baseline": en.BASELINE, "exchange": c.exchange,
                "signal_close_vnd": c.close_vnd, "entry_session": entry_session.isoformat(), "entry_cap_vnd": band["entry_cap_vnd"],
                "floor_vnd": band["floor_vnd"], "ceiling_vnd": band["ceiling_vnd"], "stop_vnd": stop,
                "time_exit_session": time_exit.isoformat(), "time_exit_sessions": n_exit, "sizing": sizing,
                "evidence": en.evidence(c, band, stop_pct=stop_pct, signal_at_ceiling=at_ceiling, sizing_status=pers["status"])
                | {"percentile": c.percentile, "unobtainable": band["unobtainable"], "stop_pct": round(stop_pct, 4)},
                "data_cutoff": fresh.get("latest_bar")})
    finally:
        for x in (crawl, app):
            if x is not None:
                x.close()

    if save and not out.stale:
        conn = init_database(settings.scanner_db, SCANNER_MIGRATIONS, db_kind="scanner", data_mode="real")
        try:
            for p in out.plans:
                key, how = store.save_plan(conn, p, now)
                p["plan_key"], out.saved[p["ticker"]] = key, how
        finally:
            conn.close()
    elif save and out.stale:
        out.notes.append("STALE_INPUT: nothing was saved. Refresh the data and re-run the scan, then run this again.")
    return out
