"""Command line entry point: `ai-scanner <command>`. Batch commands stay idempotent so a scheduler can nudge them."""
from __future__ import annotations

import argparse
import datetime as dt
import sqlite3
import sys
from pathlib import Path

from ai_stock_scanner import __version__
from ai_stock_scanner.config import ROOT, ConfigError, load_settings
from ai_stock_scanner.demo import render, run_demo
from ai_stock_scanner.alerts.inbox import list_inbox, render_item
from ai_stock_scanner import scheduling
from ai_stock_scanner.alerts.run import is_late, latest_digest, run_scan
from ai_stock_scanner.backup import service as bk
from ai_stock_scanner.holdings import commands as hc
from ai_stock_scanner.holdings.ledger import replay
from ai_stock_scanner.holdings.monitor import monitor_holdings
from ai_stock_scanner.holdings.report import render_report
from ai_stock_scanner.ingest import fundamentals
from ai_stock_scanner.ingest.calendar_sync import sync_calendar
from ai_stock_scanner.ingest.refresh import CRAWL_DELAY_S, liquid_coverage, refresh
from ai_stock_scanner.ingest.sessions import VN_TZ, closed_dates, freshness_report, render_freshness
from ai_stock_scanner.plans import results as plan_results
from ai_stock_scanner.plans import store as plan_store
from ai_stock_scanner.plans.report import render_list, render_plan
from ai_stock_scanner.storage.db import MigrationError, connect, init_database, sqlite_wal_reset_safe
from ai_stock_scanner.storage.schema import APP_STATE_MIGRATIONS, SCANNER_MIGRATIONS


def cmd_check_sqlite(args) -> int:
    ok = sqlite_wal_reset_safe()
    print(f"SQLite {sqlite3.sqlite_version}: " + ("WAL-reset fix present" if ok else
          "WARNING: this build predates the WAL-reset fix (3.44.6 / 3.50.7 / 3.51.3); see ADR-004"))
    return 0 if ok else 1


def cmd_init_db(args) -> int:
    settings = load_settings(args.config)
    for path, migrations, kind in ((settings.scanner_db, SCANNER_MIGRATIONS, "scanner"),
                                   (settings.app_state_db, APP_STATE_MIGRATIONS, "app_state")):
        init_database(path, migrations, db_kind=kind, data_mode=args.data_mode).close()
        print(f"ready: {path} (data_mode={args.data_mode})")
    return 0


def cmd_demo(args) -> int:
    print(render(run_demo(Path(args.dir) if args.dir else ROOT / "data" / "demo")))
    return 0


def _now():
    return dt.datetime.now(dt.timezone.utc)


def cmd_freshness(args) -> int:
    settings = load_settings(args.config)
    f = freshness_report(settings.crawl_db, _now(), closed_dates(settings.scanner_db))
    print(render_freshness(f))
    return 0 if f.status == "FRESH" else 1


def cmd_calendar_sync(args) -> int:
    settings = load_settings(args.config)
    scanner = init_database(settings.scanner_db, SCANNER_MIGRATIONS, db_kind="scanner", data_mode="real")
    try:
        r = sync_calendar(settings.crawl_db, scanner, _now())
    finally:
        scanner.close()
    print(f"calendar: {r.written} written, {r.resolved} resolved, {r.unconfirmed} unconfirmed, "
          f"{r.conflicts} conflicts left unchanged; observed through {r.coverage_to}")
    return 0 if r.conflicts == 0 else 1


def cmd_refresh(args) -> int:
    settings = load_settings(args.config)
    if args.all:
        n = 1500
        print(f"--all: about {n} calls at {CRAWL_DELAY_S} s spacing, roughly {n * CRAWL_DELAY_S / 3600:.1f} hours.")
    symbols = [s.strip().upper() for s in args.symbols.split(",") if s.strip()] if args.symbols else None
    r = refresh(settings, now=_now(), symbols=symbols, full=args.all, rebase=args.rebase)
    print(f"refresh: {r.status}" + (f" ({r.error_code})" if r.error_code else "") + f" - {r.message}")
    if r.freshness:
        from ai_stock_scanner.ingest.sessions import Freshness
        print(render_freshness(Freshness(**r.freshness)))
    return 0 if r.status in ("completed", "already_completed") else 1


def cmd_fundamentals(args) -> int:
    settings = load_settings(args.config)
    now = _now()
    symbols = [s.strip().upper() for s in args.symbols.split(",") if s.strip()] or None
    if args.liquid and symbols:
        raise hc.CommandError("use either --symbols or --liquid")
    if args.plan:
        todo, skipped = fundamentals.plan(settings, now, symbols, args.force, args.liquid)
        print(f"would read {len(todo)} name(s), about {len(todo) * fundamentals.SECONDS_PER_SYMBOL // 60} min"
              + (f"; {skipped} skipped (read within {settings.fundamentals.refetch_days} days)" if skipped else "")
              + (": " + ", ".join(todo) if todo else ""))
        return 0
    r = fundamentals.run_fundamentals(settings, now=now, symbols=symbols, force=args.force, liquid=args.liquid)
    print(f"fundamentals: {r.status} - {r.message}")
    if settings.ai.enabled:
        _ai_notes(settings, None)
    return 0 if r.status in ("completed", "nothing_due") else 1


def cmd_ai_notes(args) -> int:
    settings = load_settings(args.config)
    if not settings.ai.enabled:
        raise hc.CommandError("AI paragraphs are off. They send statement figures to Anthropic and cost money: read docs/USER_MANUAL.md "
                              "(AI paragraphs), then set ai.enabled: true in your config file")
    return _ai_notes(settings, [s.strip().upper() for s in args.symbols.split(",") if s.strip()] or None)


def _ai_notes(settings, symbols: list[str] | None) -> int:
    """Write the missing paragraphs of `symbols` (default: the names of interest), at most ai.max_symbols (spec v7 H4)."""
    from ai_stock_scanner.analysis import fundamentals as fu
    from ai_stock_scanner.analysis import narrate, scorecard
    from ai_stock_scanner.analysis.market import sector_name
    now, todo = _now(), []
    if settings.fundamentals_db.exists() and settings.crawl_db.exists():
        crawl, fin = connect(settings.crawl_db, readonly=True), connect(settings.fundamentals_db, readonly=True)
        try:
            icb = dict(crawl.execute("SELECT symbol, icb_code_lv2 FROM symbols"))
            for sym in symbols or fundamentals.interest(settings, now):
                fs = fu.load(fin, sym)
                if fs is None or not fs.lines:
                    continue
                card = scorecard.card(fs, fu.metrics(fs, close_kvnd=None), now.astimezone(VN_TZ).date())
                sent = narrate.source(sym, sector_name(icb.get(sym)), card)
                if narrate.current(settings.ai_notes, sym, sent) is None:
                    todo.append((sym, sent))
        finally:
            crawl.close()
            fin.close()
    done, refused = 0, []
    try:
        cl = narrate.client() if todo else None
        for sym, sent in todo[:settings.ai.max_symbols]:
            text, why = narrate.write(cl, settings.ai.model, sent)
            if text is None:
                refused.append(f"{sym} ({why})")
                continue
            narrate.store(settings.ai_notes, sym, sent, text, settings.ai.model, now)
            done += 1
    except narrate.Unavailable as exc:
        print(f"ai-notes: {done} written, stopped: {exc}. Sign in with `ant auth login` or set ANTHROPIC_API_KEY in your own terminal")
        return 1
    print(f"ai-notes: {done} written, {len(refused)} refused, {max(0, len(todo) - settings.ai.max_symbols)} left for the next run"
          + (": " + "; ".join(refused) if refused else ""))
    return 0


def cmd_backtest(args) -> int:
    """Replay the past through the filter (spec v6 F19). Reads prices and statements, changes no plan, alert or setting."""
    import json
    from ai_stock_scanner.backtest import engine, monitor, report, stats
    settings = load_settings(args.config)
    if args.action == "report":
        row = None
        if settings.scanner_db.exists():
            c = connect(settings.scanner_db, readonly=True)
            try:
                row = c.execute("SELECT backtest_id, n_tried, summary_json FROM backtest_run ORDER BY backtest_id DESC LIMIT 1").fetchone()
            except sqlite3.DatabaseError:
                row = None
            finally:
                c.close()
        if not row:
            print("No backtest yet. Run `ai-scanner backtest run` first.")
            return 1
        print(report.render(json.loads(row[2]), n_tried=row[1], backtest_id=row[0]))
        return 0
    if not settings.crawl_db.exists():
        raise hc.CommandError("there are no prices yet; run `ai-scanner refresh --all` first")
    if args.action == "signals":
        return _signals_before(settings, args.since)
    data = engine.load(settings, fundamentals.ever_liquid(settings))
    if len(data.statements) < engine.MIN_STATEMENTS * len(data.stocks):
        raise hc.CommandError(f"only {len(data.statements)} of {len(data.stocks)} names have financial statements: the financial scores would "
                              "be mostly neutral. Run `ai-scanner fundamentals --liquid` first (it resumes).")
    dev = [d for d in data.dates if d <= stats.DEV_END]
    need = stats.SEGMENTS * stats.SEGMENT_SESSIONS
    if len(dev) < need + engine.LOOKBACK_SESSIONS:
        raise hc.CommandError(f"the stored history is too short: {len(dev)} sessions up to {stats.DEV_END}")
    max_plans, trial = settings.sizing.max_candidates, None
    kw = {"breadth_min": settings.analysis.breadth_min, "min_ranked": settings.analysis.min_ranked,
          "progress": lambda n, total: print(f"  {n}/{total} sessions", file=sys.stderr)}
    if args.action == "ml":
        from ai_stock_scanner.backtest import ml
        if not ml.PYTHON.exists():
            raise hc.CommandError("the machine-learning environment .venv-research is missing (docs/USER_MANUAL.md, Backtest)")
        folder = Path(settings.resolved_data_dir()) / "research"
        ml.write_panel(data, folder, **kw)
        info = ml.train(folder, dev[-need])
        res, trial = ml.judge(data, folder, info, settings.sizing, max_plans, **kw)
        variants = dict.fromkeys([*res.picks, *info["configs"]])          # every configuration counts as tried
    else:
        variants = engine.WEEKLY | (engine.ABLATION if args.ablation else {})
        res = engine.run(data, variants, first=dev[-need], last=data.dates[-1], max_plans=max_plans, **kw)
    real = None
    if settings.scanner_db.exists():
        c = connect(settings.scanner_db, readonly=True)
        try:
            real = monitor.compare_plans(c, data, settings.sizing)
        finally:
            c.close()
    summary = report.build(res, data, settings.sizing, max_plans, real, trial)
    bid = engine.save(settings, res, summary, variants, data_to=data.dates[-1], now=_now())
    return cmd_backtest(argparse.Namespace(action="report", config=args.config)) if bid else 1


def _signals_before(settings, since: str) -> int:
    """The price signals over the years before the development segments (spec v7 F24): a check on prices nobody chose the rules on.
    Printed, not stored: that past does not change."""
    from ai_stock_scanner.backtest import engine, signals, stats
    data = engine.load(settings, fundamentals.ever_liquid(settings, since))
    data.statements = {}                                                  # not needed for a price signal
    dev = [d for d in data.dates if d <= stats.DEV_END]
    last = dev[-stats.SEGMENTS * stats.SEGMENT_SESSIONS - engine.HOLD_SESSIONS - 2]      # its trades end before the segments begin
    res = engine.run(data, {}, first=since, last=last, breadth_min=settings.analysis.breadth_min, min_ranked=settings.analysis.min_ranked,
                     progress=lambda n, total: print(f"  {n}/{total} sessions", file=sys.stderr))
    if not res.dates:
        raise hc.CommandError(f"no prices between {since} and {last}")
    print(f"{res.dates[0]} .. {res.dates[-1]}, {len(res.dates)} sessions, {len(data.stocks)} names")
    print("\n".join(signals.render(signals.measure(res, data, settings.sizing))))
    return 0


def _app_db(settings):
    return init_database(settings.app_state_db, APP_STATE_MIGRATIONS, db_kind="app_state", data_mode="real")


def _symbols(settings):
    """Known tickers from the crawl cache (None if it is not there), for typo protection."""
    return hc.known_symbols(settings.crawl_db)


def cmd_run(args) -> int:
    settings = load_settings(args.config)
    now = _now()
    trigger = "manual"
    if args.auto:
        from ai_stock_scanner.ingest.sessions import expected_session
        trigger = "catch-up" if is_late(now, expected_session(now, closed_dates(settings.scanner_db)).isoformat(),
                                        closed_dates(settings.scanner_db)) else "scheduled"
    if args.auto:
        _auto_refresh(settings, now, trigger)
    r = run_scan(settings, now=now, trigger=trigger)
    if r.status == "busy":
        print(f"run: {r.message}")
        return 1
    print(f"run: {r.status} - session {r.session}, vintage {r.vintage}" + (" (LATE)" if r.late else "")
          + f", {r.events} new alert event(s), {r.delivered} delivered to the inbox" + (f". {r.message}" if r.message else ""))
    if r.digest_text and not args.quiet:
        print()
        print(r.digest_text)
    if not args.no_backup and r.status != "busy":
        b = bk.backup_now(settings, now)
        print(f"backup: {b.status} - {b.message}" + (f" ({b.folder})" if b.folder and b.status == "ok" else ""))
    try:                                                       # last, so a channel can never hold up the analysis or the backup
        from ai_stock_scanner.alerts.dispatch import dispatch
        _print_outcomes(dispatch(settings, _now()))
    except Exception as exc:                                   # noqa: BLE001
        print(f"alerts: not sent ({type(exc).__name__})")
    return 0


def _print_outcomes(outcomes) -> None:
    for o in outcomes:
        print(f"{o.channel}: {o.status}" + (f" ({o.detail})" if o.detail else ""))


def _pair(channel: str) -> tuple[str, str, str]:
    """Ask for the bot token (hidden), then wait for the owner's one-time code in a private chat. (token, chat id, bot name)"""
    import getpass
    import secrets
    import time
    from ai_stock_scanner.alerts.channels import TITLE, BotApi
    where = "@BotFather" if channel == "telegram" else "Zalo Bot Manager"
    token = getpass.getpass(f"Token bot {TITLE[channel]} lấy từ {where} (không hiện khi gõ): ").strip()
    api = BotApi(channel, token)
    name, code = api.name(), secrets.token_hex(4)
    print(f"Token dùng được. Bot: {name}")
    if channel == "telegram":
        print(f"Mở https://t.me/{name} trên điện thoại và bấm Start.")
    print(f"Trong vòng 10 phút, nhắn cho bot đúng mã này: {code}")
    deadline, offset = time.monotonic() + 600, None
    while time.monotonic() < deadline:
        found, offset = api.messages(offset)
        for m in found:
            if secrets.compare_digest(m["text"].strip().lower().encode(), code.encode()):
                api.messages(offset, wait_s=0) if channel == "telegram" else None     # confirm, so the code is not read again
                return token, m["chat_id"], name
        time.sleep(1)
    raise hc.CommandError("không nhận được mã trong 10 phút; chưa lưu gì. Chạy lại lệnh để thử lại")


def cmd_alerts(args) -> int:
    from ai_stock_scanner.alerts import channels as ch
    from ai_stock_scanner.alerts import dispatch as ds
    settings, now = load_settings(args.config), _now()
    if args.action in ("setup", "off", "level") and args.channel not in ch.CHANNELS:
        raise hc.CommandError(f"name the channel: ai-scanner alerts {args.action} telegram|zalo")
    if args.action == "setup":
        try:
            token, chat, _name = _pair(args.channel)
        except ch.SendError as exc:
            raise hc.CommandError(f"{ch.TITLE[args.channel]} từ chối hoặc không kết nối được ({exc}); chưa lưu gì") from None
        ch.save_credentials(args.channel, token, chat)
        ds.switch(settings, args.channel, "on", _now(), ds.DEFAULT_LEVEL if args.level is None else args.level)
        print(f"Đã bật {ch.TITLE[args.channel]}. Chỉ gửi các cảnh báo tạo ra từ lúc này. Thử ngay: ai-scanner alerts test")
        return 0
    if args.action == "off":
        ds.switch(settings, args.channel, "off", now)
        ch.delete_credentials(args.channel)
        print(f"Đã tắt {ch.TITLE[args.channel]} và xóa token khỏi máy.")
        return 0
    if args.action == "level":
        if args.level is None:
            raise hc.CommandError("add --level 0, 1 or 2")
        if args.channel not in {o["channel"] for o in ds.overview(settings) if o["on"]}:
            raise hc.CommandError(f"{args.channel} is not on")
        ds.switch(settings, args.channel, "level", now, args.level)
        print(f"{ch.TITLE[args.channel]}: mức chi tiết {args.level}")
        return 0
    if args.action == "status":
        rows = ds.overview(settings)
        for o in rows:
            state = "BỊ NGẮT (token hoặc cuộc trò chuyện sai, chạy lại alerts setup)" if o["blocked"] else "bật" if o["on"] else "tắt"
            print(f"{o['title']}: {state}; mức chi tiết {o['level']}; gửi gần nhất {o['last_sent'] or 'chưa có'} (UTC)"
                  + (f"; lỗi gần nhất {o['last_error']}" if o["last_error"] else "")
                  + (f"; {o['unsent_high']} cảnh báo HIGH chưa gửi được" if o["unsent_high"] else ""))
        if not rows:
            print("Chưa có kênh nào. Bật bằng: ai-scanner alerts setup telegram (hoặc zalo)")
        return 0
    if args.action == "remind":
        state, outcomes = ds.remind(settings, now)
        print(f"session: {state}" + ("" if outcomes else "; no reminder sent"))
    else:
        outcomes = ds.send_test(settings, now) if args.action == "test" else ds.dispatch(settings, now)
        if not outcomes:
            print("No channel is on. Set one up with: ai-scanner alerts setup telegram (or zalo)")
    _print_outcomes(outcomes)
    return 1 if any(o.status in ("failed", "blocked", "not_paired") for o in outcomes) else 0


def _auto_refresh(settings, now, trigger) -> None:
    """Scheduled runs try to top up prices first, best effort: a blocked or failed refresh never stops the analysis (the
    digest then says the prices are stale). Freshness looks at the index only, so a run that stopped half-way is resumed
    when too few liquid names have the session's price; the crawler asks only for the names still behind."""
    try:
        fresh = freshness_report(settings.crawl_db, now, closed_dates(settings.scanner_db))
        if fresh.status == "FRESH" and liquid_coverage(settings, fresh.latest_bar) >= settings.analysis.coverage_min:
            return
        res = refresh(settings, now=now, trigger=trigger)
        print(f"refresh: {res.status}" + (f" ({res.error_code})" if res.error_code else ""))
    except Exception as exc:                                   # noqa: BLE001 - the analysis must still run
        print(f"refresh: skipped ({type(exc).__name__})")


def cmd_backup(args) -> int:
    settings = load_settings(args.config)
    now = _now()
    if args.action == "now":
        b = bk.backup_now(settings, now, force=args.force)
        print(f"backup: {b.status} - {b.message}")
        if b.folder:
            print(f"  folder: {b.folder}")
        for f in b.files:
            print(f"  {f['name']}: {f['bytes']:,} bytes, sha256 {f['sha256'][:12]}..., {sum(f['rows'].values()):,} rows")
        return 0 if b.status in ("ok", "skipped") else 1
    if args.action == "status":
        st = bk.backup_status(settings, now)
        print(bk.footer_line(st))
        print(f"  location: {bk.backup_root(settings)}" + (f"; {st['count']} copies kept" if st.get("count") else ""))
        d = st.get("drill")
        print("  restore drill: " + (f"passed {d['at']}" if d and d.get("passed") else
                                      f"FAILED {d['at']}: {'; '.join(d['problems'][:2])}" if d else "never run (`backup drill`)"))
        return 0
    if args.action == "verify":
        found = [{"folder": args.folder}] if args.folder else bk.list_backups(settings)[:1]
        if not found:
            print("No backup to verify.")
            return 1
        problems = bk.verify_backup(Path(found[0]["folder"]))
        print("verify: " + ("OK - hashes, integrity and row counts match" if not problems else "PROBLEMS: " + "; ".join(problems)))
        return 0 if not problems else 1
    if args.action == "drill":
        res = bk.restore_drill(settings, now, folder=args.folder)
        print("restore drill: " + ("PASSED - the backup restores into a scratch folder, opens, migrates and has every row"
                                   if res["passed"] else "FAILED - " + "; ".join(res["problems"])))
        return 0 if res["passed"] else 1
    if not args.apply:                                         # restore, preview
        res = bk.restore_drill(settings, now, folder=args.folder)
        print(("The backup verifies. " if res["passed"] else "The backup does NOT verify: " + "; ".join(res["problems"]) + ". ")
              + "Nothing was changed. Add --apply to replace the live databases (the current files are moved aside, not deleted).")
        return 0 if res["passed"] else 1
    src = args.folder or (bk.list_backups(settings)[0]["folder"] if bk.list_backups(settings) else None)
    if src is None:
        raise hc.CommandError("no backup exists")
    out = bk.restore_live(settings, Path(src), now)
    print(f"restored {', '.join(out['restored'])}" + (f"; previous files moved to {out['moved_aside']}" if out["moved_aside"] else ""))
    return 0


def cmd_ui(args) -> int:
    from ai_stock_scanner.ui.app import make_server
    settings = load_settings(args.config)
    try:
        server, app = make_server(settings, args.port)
    except OSError as exc:
        raise hc.CommandError(f"cannot listen on 127.0.0.1:{args.port} ({exc.strerror or type(exc).__name__}); is it already running? "
                              "Use --port for another port") from exc
    url = f"http://127.0.0.1:{app.port}/board"
    print(f"Screens at {url}  (this computer only; Ctrl+C to stop)")
    if args.open:
        import webbrowser
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("stopped")
    finally:
        server.server_close()
    return 0


def cmd_schedule(args) -> int:
    name, make = {"daily": (scheduling.TASK_NAME, scheduling.task_xml),
                  "fundamentals": (scheduling.FUNDAMENTALS_TASK, scheduling.fundamentals_task_xml),
                  "backtest": (scheduling.BACKTEST_TASK, scheduling.backtest_task_xml),
                  "remind": (scheduling.REMIND_TASK, scheduling.remind_task_xml),
                  "send": (scheduling.SEND_TASK, scheduling.send_task_xml)}[args.task]
    if args.action == "status":
        ok, detail = scheduling.task_status(name=name)
        print(f"Task '{name}': {detail}")
        return 0 if ok else 1
    exe = Path(sys.executable).with_name("ai-scanner.exe")
    if not exe.exists():
        raise hc.CommandError("ai-scanner.exe was not found next to this Python; install the package first (`pip install -e .`)")
    xml = make(exe, ROOT, config=args.config.resolve() if args.config else None)
    warn = scheduling.clock_warning()
    if args.out:
        scheduling.write_task_file(xml, args.out)
        print(f"wrote {args.out}")
        print(f'Register it yourself, in a normal (not administrator) terminal:\n  schtasks /Create /TN "{name}" /XML "{args.out}"')
    else:
        print(xml)
    if warn:
        print("WARNING: " + warn, file=sys.stderr)
    return 0


def cmd_digest(args) -> int:
    settings = load_settings(args.config)
    if not settings.scanner_db.exists():
        print("No digest yet. Run `ai-scanner run` first.")
        return 1
    from ai_stock_scanner.storage.db import connect
    c = connect(settings.scanner_db, readonly=True)
    try:
        d = latest_digest(c, args.session)
    finally:
        c.close()
    if not d:
        print("No digest yet. Run `ai-scanner run` first.")
        return 1
    print(d["text"])
    return 0


def cmd_analyze(args) -> int:
    """The stored snapshot row of one stock (written by `run`); nothing is recomputed, so it matches the digest."""
    from ai_stock_scanner.analysis.commentary import render_text
    from ai_stock_scanner.analysis.snapshot import latest_context, stock_row
    settings = load_settings(args.config)
    ctx = row = None
    if settings.scanner_db.exists():
        c = connect(settings.scanner_db, readonly=True)
        try:
            ctx = latest_context(c)
            row = stock_row(c, args.ticker, ctx) if ctx else None
        finally:
            c.close()
    if not ctx:
        print("No snapshot yet. Run `ai-scanner run` first.")
        return 1
    if not row:
        print(f"{args.ticker.upper()} is not in the snapshot of session {ctx['session']}: only active ordinary stocks on "
              "HOSE, HNX and UPCoM, held tickers and tickers with an open buy plan are analysed.")
        return 1
    print(render_text(row, ctx.get("market")))
    print()
    print(_financial_text(settings, args.ticker.upper(), row["metrics"]))
    return 0


def _financial_text(settings, ticker: str, m: dict) -> str:
    """The TÀI CHÍNH section of `analyze` (spec v3 S11c), from fundamentals.sqlite at the snapshot's close."""
    from ai_stock_scanner.analysis import fundamentals as fu
    from ai_stock_scanner.analysis.snapshot import statements
    found = statements(settings, ticker, m.get("close"))
    if found is None:
        return fu.render_text(None, None, [])
    fs, mets = found
    return fu.render_text(fs, mets, fu.comments(fs, mets, dt.datetime.now(VN_TZ).date()))


def cmd_watch(args) -> int:
    """The watchlist: tickers the daily run evaluates (S8). Watching is not owning: no quantity is ever attached."""
    settings = load_settings(args.config)
    if args.action in ("add", "remove"):
        if not args.ticker:
            raise hc.CommandError(f"watch {args.action} needs a ticker")
        known = _symbols(settings)
        t = args.ticker.strip().upper()
        if args.action == "add" and known is not None and t not in known and not args.allow_unknown:
            raise hc.CommandError(f"{t} is not in the symbol list; check the spelling or add --allow-unknown")
        app = _app_db(settings)
        try:
            done = (hc.watchlist_add(app, ticker=t, note=args.note, now=_now()) if args.action == "add"
                    else hc.watchlist_remove(app, ticker=t))
        finally:
            app.close()
        print(f"{t}: " + ({"add": "added", "remove": "removed"}[args.action] if done else
                          {"add": "already on the watchlist", "remove": "not on the watchlist"}[args.action]))
        return 0
    app = _app_db(settings)
    try:
        tickers = hc.watchlist_tickers(app)
    finally:
        app.close()
    states = {}
    if settings.scanner_db.exists():
        sc = connect(settings.scanner_db, readonly=True)
        try:
            states = {r[0]: (r[1], r[2]) for r in sc.execute("SELECT ticker, state, session_date FROM watchlist_state_latest")}
        except sqlite3.DatabaseError:
            states = {}
        finally:
            sc.close()
    if not tickers:
        print("The watchlist is empty. Add a ticker with `ai-scanner watch add TICKER`.")
    for t in tickers:
        st = states.get(t)
        print(f"{t:<6} " + (f"{st[0]:<18} (session {st[1]})" if st else "not evaluated yet (run `ai-scanner run`)"))
    return 0


def cmd_inbox(args) -> int:
    settings = load_settings(args.config)
    items = list_inbox(settings, include_acked=args.all)
    if args.action == "ack":
        keys = [i["key"] for i in items] if args.event_id == "all" else [args.event_id]
        app = _app_db(settings)
        try:
            n = hc.ack_events(app, keys)
        finally:
            app.close()
        print(f"acknowledged {n} item(s) (nothing is deleted; a new transition still raises a new alert)")
        return 0
    if not items:
        print("Inbox is empty." if args.all else "No unread alerts.")
        return 0
    for i in items:
        print(render_item(i))
        print()
    return 0


def cmd_holdings(args) -> int:
    settings = load_settings(args.config)
    print(render_report(monitor_holdings(settings, _now())))
    return 0


def cmd_trade(args) -> int:
    settings = load_settings(args.config)
    app = _app_db(settings)
    try:
        common = dict(known_symbols=_symbols(settings), closed_dates=closed_dates(settings.scanner_db))
        if args.action == "add" and args.plan:
            plan, status = _plan_and_status(settings, app, args.plan)
            r = hc.record_fill(app, plan, status=status, ticker=args.ticker, trade_date=args.date, quantity=args.qty,
                               price_vnd=args.price, fee_vnd=args.fee, note=args.note, allow_unknown_ticker=args.allow_unknown, **common)
            print(f"recorded trade {r.trade_id} against plan {plan['plan_key']}")
            for d in r.deviations:
                print(f"  deviation {d['code']}: {d['detail']}")
            print("  stop and time exit saved for monitoring" if r.plan_seeded else
                  f"  stop NOT saved ({r.seed_error}). Set one with: ai-scanner plan --ticker {plan['ticker']} --stop <VND>")
        elif args.action == "add":
            tid = hc.add_trade(app, ticker=args.ticker, side=args.side, trade_date=args.date, quantity=args.qty,
                               price_vnd=args.price, fee_vnd=args.fee, tax_vnd=args.tax, note=args.note,
                               allow_unknown_ticker=args.allow_unknown, **common)
            print(f"recorded trade {tid}")
        elif args.action == "void":
            hc.void_trade(app, args.trade_id, args.reason)
            print(f"voided trade {args.trade_id}")
        elif args.action == "import":
            r = hc.import_trades_csv(app, args.file, dry_run=args.dry_run, allow_duplicates=args.allow_duplicates,
                                     allow_unknown_ticker=args.allow_unknown, **common)
            print(f"{'checked' if r.dry_run else 'imported'} {r.rows} rows" + (" (dry run, nothing written)" if r.dry_run else ""))
        else:                                                  # list
            voided = {r[0] for r in app.execute("SELECT trade_id FROM trade_void")}
            for t in hc.load_trades(app, include_voided=True):
                print(f"{t.trade_id:>4} {t.trade_date} {t.side:<4} {t.ticker:<6} {t.quantity:>8,} @ {t.price_vnd:>9,}"
                      f"  fee {t.fee_vnd if t.fee_vnd is not None else '-'}  tax {t.tax_vnd if t.tax_vnd is not None else '-'}"
                      + ("   VOIDED" if t.trade_id in voided else ""))
    finally:
        app.close()
    return 0


def _plan_and_status(settings, app, key: str):
    """A saved buy plan and its derived status. Plans live in scanner.sqlite; the owner's outcomes live in app_state."""
    try:
        return plan_store.load_plan_status(settings, app, key, _now().astimezone(VN_TZ).date())
    except LookupError as exc:
        raise hc.CommandError(exc.args[0]) from exc


def cmd_buy(args) -> int:
    settings = load_settings(args.config)
    if args.action == "results":
        if not settings.scanner_db.exists():
            print("No buy plans saved.")
            return 0
        sc = connect(settings.scanner_db, readonly=True)
        try:
            print(plan_results.render_report(plan_results.report(sc)))
        finally:
            sc.close()
        return 0
    app = _app_db(settings)
    try:
        if args.action == "show":
            plan, st = _plan_and_status(settings, app, args.key)
            print(render_plan(plan, st))
        elif args.action == "list":
            if not settings.scanner_db.exists():
                print("No buy plans saved.")
                return 0
            sc = connect(settings.scanner_db, readonly=True)
            try:
                rows = plan_store.latest_plans(sc)
            except sqlite3.DatabaseError:
                rows = []
            finally:
                sc.close()
            outcomes, fills = plan_store.owner_records(app)
            today = _now().astimezone(VN_TZ).date()
            withs = [(p, plan_store.derive_status(p, outcomes, fills, today)) for p in rows]
            print(render_list(withs if args.all else [x for x in withs if x[1] in ("ENTRY_SETUP", "FILLED")]))
        else:                                                   # cancel | skip
            plan, st = _plan_and_status(settings, app, args.key)
            outcome = "CANCELLED" if args.action == "cancel" else ("SKIPPED_GAP_UP" if args.gap_up else "SKIPPED_OTHER")
            hc.record_plan_outcome(app, plan_key=plan["plan_key"], outcome=outcome, reason=args.reason)
            print(f"{plan['plan_key']}: recorded {outcome}")
    finally:
        app.close()
    return 0


def cmd_plan(args) -> int:
    settings = load_settings(args.config)
    app = _app_db(settings)
    try:
        pos = replay(hc.load_trades(app)).get(args.ticker.upper())
        avg = pos.avg_cost_vnd if pos and pos.quantity else None
        pid = hc.set_plan(app, ticker=args.ticker, stop_vnd=args.stop, target_vnd=args.target,
                          time_exit_sessions=args.time_exit, note=args.note, avg_cost_vnd=avg)
        print(f"saved plan {pid} for {args.ticker.upper()}" + ("" if avg else " (no open position yet)"))
    finally:
        app.close()
    return 0


def cmd_broker(args) -> int:
    settings = load_settings(args.config)
    app = _app_db(settings)
    try:
        hc.set_broker_position(app, ticker=args.ticker, as_of=args.as_of, quantity=args.qty, sellable_quantity=args.sellable)
        print(f"recorded broker position for {args.ticker.upper()}")
    finally:
        app.close()
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="ai-scanner", description="Local end-of-day scanner (analysis and alerts only).")
    p.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = p.add_subparsers(dest="command", required=True)
    sub.add_parser("check-sqlite", help="report whether this SQLite build has the WAL-reset fix").set_defaults(func=cmd_check_sqlite)
    q = sub.add_parser("init-db", help="create or migrate scanner.sqlite and app_state.sqlite")
    q.add_argument("--config", type=Path, default=None, help="YAML settings file (default: built-in defaults)")
    q.add_argument("--data-mode", choices=("fixture", "real"), default="real")
    q.set_defaults(func=cmd_init_db)
    for name, fn, text in (("freshness", cmd_freshness, "report how current the local daily bars are (read-only)"),
                           ("calendar-sync", cmd_calendar_sync, "derive the exchange calendar from observed bars")):
        c = sub.add_parser(name, help=text)
        c.add_argument("--config", type=Path, default=None)
        c.set_defaults(func=fn)
    r = sub.add_parser("refresh", help="top up daily bars through the vnstock environment, then report freshness")
    r.add_argument("--config", type=Path, default=None)
    r.add_argument("--symbols", default="", help="extra comma-separated symbols (indices and watchlist are always included)")
    r.add_argument("--all", action="store_true", help="every live symbol: about 4 hours at the 10 s crawl spacing")
    r.add_argument("--rebase", action="store_true",
                   help="replace the history of symbols whose new bars disagree with the stored ones (a re-adjustment "
                        "after a dividend or split); the old rows are archived, a different price unit is still refused")
    r.set_defaults(func=cmd_refresh)
    fu = sub.add_parser("fundamentals", help="read quarterly financial statements of the names of interest (held, setups, "
                        "watchlist, candidates) through the vnstock environment; about 75 s per name")
    fu.add_argument("--config", type=Path, default=None)
    fu.add_argument("--symbols", default="", help="comma-separated names instead of the names of interest")
    fu.add_argument("--liquid", action="store_true", help="every name that ever passed the liquidity gate since 2022, for the "
                    "backtest (hours; stop with Ctrl+C and run it again to continue)")
    fu.add_argument("--force", action="store_true", help="also read names fetched within fundamentals.refetch_days")
    fu.add_argument("--plan", action="store_true", help="only print which names would be read")
    fu.set_defaults(func=cmd_fundamentals)
    an_ = sub.add_parser("ai-notes", help="let Claude write a short paragraph from each statement score (off by default; costs money)")
    an_.add_argument("--symbols", default="", help="comma-separated names instead of the names of interest")
    an_.add_argument("--config", type=Path, default=None)
    an_.set_defaults(func=cmd_ai_notes)
    bt_ = sub.add_parser("backtest", help="replay the past through the candidate filter, after costs: run | report | ml | signals")
    bt_.add_argument("action", choices=("run", "report", "ml", "signals"), help="run: a few minutes, stored; report: show the latest one; "
                     "signals: only the price signals, over the years before that (not stored); "
                     "ml: train the registered models and judge the best one against the filter in use (needs .venv-research)")
    bt_.add_argument("--since", type=lambda x: dt.date.fromisoformat(x).isoformat(), default="2015-04-01", metavar="YYYY-MM-DD", help="signals: the first session")
    bt_.add_argument("--ablation", action="store_true", help="also leave out each factor group and rule in turn")
    bt_.add_argument("--config", type=Path, default=None)
    bt_.set_defaults(func=cmd_backtest)
    ru = sub.add_parser("run", help="analyse holdings, record alert events, write the digest, deliver to the inbox")
    ru.add_argument("--config", type=Path, default=None)
    ru.add_argument("--auto", action="store_true", help="scheduler mode: marks the run scheduled or catch-up")
    ru.add_argument("--quiet", action="store_true", help="do not print the digest")
    ru.add_argument("--no-backup", action="store_true", help="skip the verified backup that normally follows a run")
    ru.set_defaults(func=cmd_run)
    dg_ = sub.add_parser("digest", help="show the latest end-of-day digest")
    dg_.add_argument("--config", type=Path, default=None)
    dg_.add_argument("--session", default=None, help="a specific session date YYYY-MM-DD")
    dg_.set_defaults(func=cmd_digest)
    an = sub.add_parser("analyze", help="commentary and the 7-criteria checklist of one stock, from the latest snapshot (read-only)")
    an.add_argument("ticker")
    an.add_argument("--config", type=Path, default=None)
    an.set_defaults(func=cmd_analyze)
    w = sub.add_parser("watch", help="the watchlist the daily run evaluates: add | remove | list (watching is not owning)")
    w.add_argument("action", choices=("add", "remove", "list"))
    w.add_argument("ticker", nargs="?", default=None)
    w.add_argument("--note", default=None)
    w.add_argument("--allow-unknown", action="store_true", help="accept a ticker missing from the symbol list")
    w.add_argument("--config", type=Path, default=None)
    w.set_defaults(func=cmd_watch)
    ib = sub.add_parser("inbox", help="unread alerts (HIGH first); `inbox ack all` marks them read")
    ib.add_argument("action", nargs="?", choices=("ack",), default=None)
    ib.add_argument("event_id", nargs="?", default=None, help="an event id, or `all`")
    ib.add_argument("--all", action="store_true", help="include acknowledged items")
    ib.add_argument("--config", type=Path, default=None)
    ib.set_defaults(func=cmd_inbox)
    h = sub.add_parser("holdings", help="status of every open position: P&L, stop, sellable quantity, alerts (read-only)")
    h.add_argument("--config", type=Path, default=None)
    h.set_defaults(func=cmd_holdings)
    t = sub.add_parser("trade", help="record or inspect the fills you actually made (prices in whole VND)")
    t.add_argument("--config", type=Path, default=None)
    ts = t.add_subparsers(dest="action", required=True)
    a = ts.add_parser("add")
    a.add_argument("--ticker", required=True)
    a.add_argument("--side", required=True, choices=("buy", "sell", "BUY", "SELL"))
    a.add_argument("--date", required=True, help="trade session, YYYY-MM-DD")
    a.add_argument("--qty", required=True)
    a.add_argument("--price", required=True, help="VND per share, e.g. 25450")
    a.add_argument("--fee", default=None, help="total fee in VND from the broker confirmation (omit if unknown)")
    a.add_argument("--tax", default=None, help="sale tax in VND from the confirmation (sells only; omit if unknown)")
    a.add_argument("--note", default=None)
    a.add_argument("--plan", default=None, help="buy plan id (from `buy list`): links the fill, shows deviations, saves the stop")
    a.add_argument("--allow-unknown", action="store_true", help="accept a ticker missing from the symbol list")
    v = ts.add_parser("void")
    v.add_argument("trade_id", type=int)
    v.add_argument("--reason", required=True)
    i = ts.add_parser("import", help="CSV with columns date,ticker,side,quantity,price[,fee,tax,note]; all or nothing")
    i.add_argument("file", type=Path)
    i.add_argument("--dry-run", action="store_true")
    i.add_argument("--allow-duplicates", action="store_true")
    i.add_argument("--allow-unknown", action="store_true")
    ts.add_parser("list")
    t.set_defaults(func=cmd_trade)
    bu = sub.add_parser("buy", help="the buy plans `run` made: entry band, stop, size limit (setups for review, not orders)")
    bu.add_argument("--config", type=Path, default=None)
    bs = bu.add_subparsers(dest="action", required=True)
    ls = bs.add_parser("list", help="open and filled plans (--all for every plan)")
    ls.add_argument("--all", action="store_true")
    sh = bs.add_parser("show")
    sh.add_argument("key")
    bs.add_parser("results", help="what each plan returned by its time exit, per week (small sample, not evidence)")
    for nm, text in (("cancel", "you decided not to place the order"), ("skip", "you did not buy (use --gap-up if the open was above the band)")):
        x = bs.add_parser(nm, help=text)
        x.add_argument("key")
        x.add_argument("--reason", default=None)
        if nm == "skip":
            x.add_argument("--gap-up", action="store_true")
    bu.set_defaults(func=cmd_buy)
    pl = sub.add_parser("plan", help="save the stop (and optional target / time exit) of a position")
    pl.add_argument("--config", type=Path, default=None)
    pl.add_argument("--ticker", required=True)
    pl.add_argument("--stop", required=True, help="VND per share")
    pl.add_argument("--target", default=None)
    pl.add_argument("--time-exit", default=None, help="sessions until the time exit (default from config)")
    pl.add_argument("--note", default=None)
    pl.set_defaults(func=cmd_plan)
    b = sub.add_parser("broker", help="record what your broker app shows for a ticker (the live bound on sellable shares)")
    b.add_argument("--config", type=Path, default=None)
    b.add_argument("--ticker", required=True)
    b.add_argument("--as-of", required=True)
    b.add_argument("--qty", required=True)
    b.add_argument("--sellable", required=True)
    b.set_defaults(func=cmd_broker)
    bkp = sub.add_parser("backup", help="verified copies of your records (now | status | verify | drill | restore)")
    bkp.add_argument("--config", type=Path, default=None)
    bkp.add_argument("action", choices=("now", "status", "verify", "drill", "restore"))
    bkp.add_argument("folder", nargs="?", type=Path, default=None, help="a specific backup folder (default: the newest)")
    bkp.add_argument("--force", action="store_true", help="copy even if a recent verified copy exists")
    bkp.add_argument("--apply", action="store_true", help="restore: really replace the live databases")
    bkp.set_defaults(func=cmd_backup)
    ui = sub.add_parser("ui", help="open the local screens (watch desk, signals, market, holdings, plans, inbox, journal, system) on this computer only")
    ui.add_argument("--config", type=Path, default=None)
    ui.add_argument("--port", type=int, default=8765)
    ui.add_argument("--open", action="store_true", help="open the default browser")
    ui.set_defaults(func=cmd_ui)
    sch = sub.add_parser("schedule", help="print the Windows Task Scheduler task (you register it) or query its status")
    sch.add_argument("action", choices=("xml", "status"))
    sch.add_argument("--out", type=Path, default=None, help="write the task file (UTF-16) instead of printing")
    sch.add_argument("--task", choices=("daily", "fundamentals", "backtest", "remind", "send"), default="daily",
                     help="daily: the end-of-day run (default); fundamentals: the weekly financial-statement read; "
                          "remind: 15:00 session reminder by phone; send: 16:30 and 20:00 retry of waiting messages")
    sch.add_argument("--config", type=Path, default=None, help="settings file the scheduled run should use")
    sch.set_defaults(func=cmd_schedule)
    al = sub.add_parser("alerts", help="phone messages through your own Telegram or Zalo bot: setup | test | status | level | send | remind | off")
    al.add_argument("action", choices=("setup", "test", "status", "level", "send", "remind", "off"))
    al.add_argument("channel", nargs="?", choices=("telegram", "zalo"), default=None, help="for setup, level and off")
    al.add_argument("--level", type=int, choices=(0, 1, 2), default=None,
                    help="0: counts only; 1: tickers and states; 2: also close, stop and entry cap (default at setup)")
    al.add_argument("--config", type=Path, default=None)
    al.set_defaults(func=cmd_alerts)
    d = sub.add_parser("demo", help="run the labelled synthetic demo (no credentials, no real data)")
    d.add_argument("--dir", default=None, help="demo directory (default: data/demo)")
    d.set_defaults(func=cmd_demo)
    return p


def main(argv=None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except (ConfigError, MigrationError, hc.CommandError, bk.BackupError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
