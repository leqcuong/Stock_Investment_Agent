"""The local web screens: the watch desk, signals, market, and "Sổ của tôi" (holdings, plans, backtest, inbox, journal, system).

A deliberately small server (standard library only): it is bound to 127.0.0.1, checks the Host header (DNS-rebinding),
requires a per-process token on every form post (CSRF) and a same-origin Origin header when one is sent, sends no cookies and
loads nothing from the network. All writes go through `holdings/commands.py`, the single writer of app_state.sqlite; the
screens add no rules of their own. `App.handle` takes a request and returns a response without any socket, so it is tested
directly. Nothing here places an order.

The owner may look at the screens from their own phone through Tailscale Serve (ADR-016): such a request must name the configured
host and carry the configured login, which Serve adds itself, and it can only read.

The desk, the signal table and the market page load /static/board.js (keys, and on the desk the chart, drawn from the read-only
JSON of /api/bars). Their CSP allows scripts and fetches from this origin only; every other page keeps the no-script policy.
/static/ serves a fixed list of files that ship with the package (docs/THIRD_PARTY.md).
"""
from __future__ import annotations

import datetime as dt
import json
import secrets
import sqlite3
import sys
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlsplit

from ai_stock_scanner import scheduling
from ai_stock_scanner.alerts.dispatch import overview as channel_overview
from ai_stock_scanner.alerts.inbox import list_inbox
from ai_stock_scanner.alerts.run import latest_digest
from ai_stock_scanner.analysis import chart as ch
from ai_stock_scanner.analysis import fundamentals as fu
from ai_stock_scanner.analysis import narrate
from ai_stock_scanner.analysis import scorecard
from ai_stock_scanner.analysis import snapshot as sn
from ai_stock_scanner.analysis.features import SIZES, size_of
from ai_stock_scanner.analysis.market import sector_name
from ai_stock_scanner.backtest import monitor, report
from ai_stock_scanner.backtest import signals as bs
from ai_stock_scanner.backup import service as bk
from ai_stock_scanner.config import Settings
from ai_stock_scanner.holdings import commands as hc
from ai_stock_scanner.holdings.ledger import replay
from ai_stock_scanner.holdings.monitor import load_plans, monitor_holdings, rebase_notices
from ai_stock_scanner.ingest.progress import running_tasks
from ai_stock_scanner.ingest.refresh import key_status, session_status
from ai_stock_scanner.ingest.sessions import VN_TZ, closed_dates, expected_session, freshness_report, sessions_between
from ai_stock_scanner.plans import results as pr
from ai_stock_scanner.plans import store as plan_store
from ai_stock_scanner.storage.db import connect, init_database, sqlite_wal_reset_safe
from ai_stock_scanner.storage.schema import APP_STATE_MIGRATIONS
from ai_stock_scanner.ui import board as bd
from ai_stock_scanner.ui import book
from ai_stock_scanner.ui import market as mk
from ai_stock_scanner.ui import panel as pn
from ai_stock_scanner.ui import views as v

MAX_BODY = 64 * 1024
TITLES = dict(v.MINE)                      # path -> title of the pages under "Sổ của tôi"
SECURITY = {"Cache-Control": "no-store", "X-Frame-Options": "DENY", "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer",
            "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'"}
BOARD_CSP = ("default-src 'none'; script-src 'self'; connect-src 'self'; style-src 'unsafe-inline'; form-action 'self'; "
             "base-uri 'none'; frame-ancestors 'none'")
SESSION_TTL = dt.timedelta(minutes=5)      # the data-source session is read by a subprocess: at most this often
RELOAD_S = 30                              # System reloads itself this often while a refresh or analysis runs
STATIC_DIR = Path(__file__).resolve().parent / "static"
STATIC = {"board.js": "text/javascript; charset=utf-8",
          "lightweight-charts.standalone.production.js": "text/javascript; charset=utf-8",
          "LICENSE-lightweight-charts.txt": "text/plain; charset=utf-8"}
FORWARDED = ("x-forwarded-for", "x-forwarded-host", "tailscale-user-login")        # any of these: the request came through a proxy
# a view-only page: no form that writes, nor a panel that holds nothing else
REMOTE_CSS = ("form[method=post],.panel:has(>h2+form:last-child),.panel:has(>h2+p+form:last-child){display:none}"
              "main::before{content:'Đang xem từ xa: chỉ xem, muốn ghi thì mở trên máy tính.';display:block;padding:.3rem 1rem;color:var(--mut);font-size:.85rem}")
BOARD_SCRIPTS = ("/static/lightweight-charts.standalone.production.js", "/static/board.js")


@dataclass
class Response:
    status: int
    body: bytes
    headers: dict = field(default_factory=dict)

    @property
    def text(self) -> str:
        return self.body.decode("utf-8")


def _page(status: int, text: str, extra: dict | None = None) -> Response:
    return Response(status, text.encode("utf-8"), {"Content-Type": "text/html; charset=utf-8", **SECURITY, **(extra or {})})


def _json(status: int, obj) -> Response:
    return Response(status, json.dumps(obj, ensure_ascii=False).encode("utf-8"), {"Content-Type": "application/json; charset=utf-8", **SECURITY})


def _q(q: dict, key: str, default: str = "") -> str:
    return (q.get(key) or [default])[0]


def _ticker(q: dict) -> str:
    t = _q(q, "t").strip().upper()[:12]
    return t if t.isalnum() else ""


class App:
    def __init__(self, settings: Settings, now_fn=None, port: int = 8765, token: str | None = None, session_fn=None,
                 key_fn=None):
        self.settings = settings
        self.now = now_fn or (lambda: dt.datetime.now(dt.timezone.utc))
        self.port = port
        self.token = token or secrets.token_urlsafe(24)
        self.sched_text = "Chưa kiểm tra trong lần mở này (bấm nút bên dưới)."
        self.session_fn = session_fn or session_status          # (settings, now) -> dict; a subprocess, so cached
        self.key_fn = key_fn or key_status                      # (settings) -> dict | None; a subprocess, so cached
        self._session: tuple[dt.datetime, dict, dict | None] | None = None

    def _probe(self) -> tuple[dict, dict | None]:
        """The data source's session (spec v2 F7.2) and the statement source's key countdown (spec v3 S11a), read at most
        every SESSION_TTL; never fails the page."""
        now = self._now()
        if self._session is None or now - self._session[0] > SESSION_TTL:
            try:
                ses = self.session_fn(self.settings, now)
            except Exception:                                    # noqa: BLE001 - shown as "cannot be read"
                ses = {"source": self.settings.vnstock.source, "state": "UNKNOWN"}
            try:
                key = self.key_fn(self.settings)
            except Exception:                                    # noqa: BLE001
                key = {"source": self.settings.fundamentals.source, "state": "UNKNOWN"}
            self._session = (now, ses, key)
        return self._session[1], self._session[2]

    def _source_session(self) -> dict:
        return self._probe()[0]

    def _source_key(self) -> dict | None:
        return self._probe()[1]

    # ------------------------------------------------------------------------------------------ request handling
    def allowed_hosts(self) -> set[str]:
        return {f"127.0.0.1:{self.port}", f"localhost:{self.port}"}

    def handle(self, method: str, target: str, headers: dict, body: bytes = b"") -> Response:
        h = {k.lower(): val for k, val in headers.items()}
        host, away = h.get("host", ""), self.settings.remote
        remote = bool(away.host and away.login) and host.lower() == away.host.lower()
        if not remote and host not in self.allowed_hosts():
            return _page(421, "<h1>Sai địa chỉ</h1>")
        if remote or any(k in h for k in FORWARDED):
            if not (away.login and h.get("tailscale-user-login", "").casefold() == away.login.casefold()):
                return _page(403, "<h1>Tài khoản này không được xem</h1>")
            if method != "GET":
                return _page(403, "<h1>Từ xa chỉ xem được</h1><p>Muốn ghi, mở trang trên máy tính.</p>")
            r = self._route(method, target, h, body)
            r.body = r.body.replace(b"</style>", REMOTE_CSS.encode("utf-8") + b"</style>", 1)
            return r
        return self._route(method, target, h, body)

    def _route(self, method: str, target: str, h: dict, body: bytes) -> Response:
        try:
            u = urlsplit(target)
            if method == "GET":
                return self._get(u.path, parse_qs(u.query))
            if method == "POST" and u.path.startswith("/act/"):
                return self._post(u.path[5:], h, body)
            return _page(405 if u.path in TITLES or u.path.startswith("/act/") else 404, "<h1>Không có trang này</h1>")
        except Exception as exc:                                  # noqa: BLE001 - never show internals; keep the class for the log
            print(f"ui: unexpected {type(exc).__name__}", file=sys.stderr)
            return _page(500, "<h1>Có lỗi</h1><p>Chi tiết cố ý không hiện ở đây. Xem cửa sổ terminal.</p>")

    def _get(self, path: str, q: dict) -> Response:
        msg, lvl = (q.get("msg") or [None])[0], (q.get("lvl") or ["ok"])[0]
        msg = msg[:300] if msg else None
        if path == "/":                                            # the page the address opens on; an old bookmark lands here too
            return Response(303, b"", {"Location": "/board", **SECURITY})
        if path in TITLES:
            body = getattr(self, "_p_" + path[1:])(q)
            body, kw = body if isinstance(body, tuple) else (body, {})          # a page may ask for layout options
            return _page(200, v.layout(TITLES[path], path, body, msg=msg, level=lvl, bar=self._bar(), **kw))
        if path in ("/board", "/signals"):
            return self._board(path, q, msg, lvl)
        if path == "/market":
            return self._market(path)
        if path in ("/api/board", "/api/stock", "/api/bars"):
            return getattr(self, "_api_" + path[5:])(q)
        if path.startswith("/static/"):
            name = path[8:]
            if name not in STATIC:
                return _page(404, "<h1>Không có tệp này</h1>")
            return Response(200, (STATIC_DIR / name).read_bytes(), {**SECURITY, "Content-Type": STATIC[name]})
        if path == "/plan":
            key = (q.get("key") or [""])[0]
            app = self._app_ro()
            try:
                plan, st = plan_store.load_plan_status(self.settings, app, key, self._today())
            except LookupError as exc:
                return _page(404, v.layout("Không có kế hoạch này", "/plans", f"<div class='card banner bad'>{v.esc(exc.args[0])}</div>"))
            finally:
                if app is not None:
                    app.close()
            return _page(200, v.layout(f"Kế hoạch {plan['ticker']}", "/plans", book.plan_detail(plan, st, self.token, self._today().isoformat()), msg=msg,
                                         level=lvl, bar=self._bar()))
        return _page(404, v.layout("Không có trang này", "", "<div class='card'>Chọn một trang ở thanh trên cùng.</div>"))

    def _post(self, name: str, h: dict, body: bytes) -> Response:
        if len(body) > MAX_BODY:
            return _page(413, "<h1>Dữ liệu gửi lên quá lớn</h1>")
        origin = h.get("origin")
        if origin and origin not in {f"http://{x}" for x in self.allowed_hosts()}:
            return _page(403, "<h1>Từ chối yêu cầu từ trang khác</h1>")
        form = {k: val[0].strip() for k, val in parse_qs(body.decode("utf-8", "replace"), keep_blank_values=True, max_num_fields=40).items()}
        if not secrets.compare_digest(form.pop("_token", ""), self.token):
            return _page(403, "<h1>Thiếu hoặc sai mã của biểu mẫu</h1><p>Tải lại trang rồi thử lại.</p>")
        nxt = form.pop("_next", "/board")
        nxt = nxt if (nxt in TITLES or nxt.startswith(("/plan?key=", "/board?", "/signals?")) or nxt == "/board") else "/board"
        handler = getattr(self, "_a_" + name, None)
        if handler is None:
            return _page(404, "<h1>Không có thao tác này</h1>")
        try:
            msg, lvl = handler(form), "ok"
        except (hc.CommandError, bk.BackupError, LookupError, ValueError) as exc:
            msg, lvl = (exc.args[0] if isinstance(exc, LookupError) else str(exc)), "err"
        sep = "&" if "?" in nxt else "?"
        return Response(303, b"", {"Location": nxt + sep + urlencode({"msg": msg[:300], "lvl": lvl}), **SECURITY})

    # ------------------------------------------------------------------------------------------ helpers
    def _now(self) -> dt.datetime:
        return self.now()

    def _today(self) -> dt.date:
        return self._now().astimezone(VN_TZ).date()

    def _app_ro(self):
        return connect(self.settings.app_state_db, readonly=True) if self.settings.app_state_db.exists() else None

    def _scanner_ro(self):
        return connect(self.settings.scanner_db, readonly=True) if self.settings.scanner_db.exists() else None

    def _writer(self):
        return init_database(self.settings.app_state_db, APP_STATE_MIGRATIONS, db_kind="app_state", data_mode="real")

    def _last_ingest(self):
        sc = self._scanner_ro()
        if sc is None:
            return None
        try:
            r = sc.execute("SELECT status, error_code FROM analysis_run WHERE kind='ingest' ORDER BY run_id DESC LIMIT 1").fetchone()
            return {"status": r[0], "error_code": r[1]} if r else None
        except Exception:                                          # noqa: BLE001 - a missing table is simply "no attempt yet"
            return None
        finally:
            sc.close()

    # ------------------------------------------------------------------------------------------ board (S7)
    def _snapshot_view(self, fn):
        """fn(scanner connection, latest snapshot context) on the read-only scanner.sqlite; None when there is no snapshot."""
        sc = self._scanner_ro()
        if sc is None:
            return None
        try:
            context = sn.latest_context(sc)
            return fn(sc, context) if context else None
        finally:
            sc.close()

    def _bar(self) -> str:
        return mk.top_bar(self._snapshot_view(lambda sc, c: c), keys=False)

    def _watched(self) -> list[str]:
        app = self._app_ro()
        if app is None:
            return []
        try:
            return hc.watchlist_tickers(app)
        finally:
            app.close()

    def _market(self, path: str) -> Response:
        watched = self._watched()
        ctx = self._snapshot_view(lambda sc, c: {"context": c, "rows": sn.priced_rows(sc, c), "watch": [r for t in watched if (r := sn.stock_row(sc, t, c))]}) or {"context": None}
        ctx |= {"sector_min_names": self.settings.analysis.sector_min_names, "history": None}
        if ctx["context"] and ctx["context"]["asof"] and self.settings.crawl_db.exists():
            crawl = connect(self.settings.crawl_db, readonly=True)
            try:
                ctx["history"] = sn.market_history(crawl, ctx["context"]["asof"], [r["symbol"] for r in ctx["rows"]], mk.INDEX_SESSIONS, mk.BREADTH_SESSIONS)
            finally:
                crawl.close()
        return self._script_page("Thị trường", path, mk.page(ctx), ctx["context"], extra_css=mk.CSS, main_class="market")

    def _open_setup(self, ticker: str, session: str) -> dict | None:
        return next((p for p in plan_store.active_setups(self.settings.scanner_db, self.settings.app_state_db, session)
                     if p["ticker"] == ticker), None)

    def _script_page(self, title: str, path: str, body: str, context: dict | None, *, chart: bool = False, **kw) -> Response:
        """A Vietnamese page with the header's market bar and board.js (keys; with `chart` also the chart library)."""
        page = v.layout(title, path, body, bar=mk.top_bar(context), scripts=BOARD_SCRIPTS if chart else BOARD_SCRIPTS[1:], **kw)
        return _page(200, page, {"Content-Security-Policy": BOARD_CSP})

    def _board(self, path, q, msg, lvl) -> Response:
        """The desk /board, or its group as a full table /signals."""
        t, g, s, d, x, i, z = _ticker(q), _q(q, "g"), _q(q, "s"), _q(q, "d"), _q(q, "x"), _q(q, "i"), _q(q, "z")
        x = x if x in bd.EXCHANGES else None
        every, z = z == "all", z if z in {k for k, _, _ in SIZES} else None

        def read(sc, context):
            counts = sn.group_counts(sc, context)
            group = g if g in bd.GROUP_NAMES else bd.default_group(counts)
            sector = i if group == "sector" and i in {r["icb"] for r in context["market"].get("sectors", [])} else None
            rows = (sn.sector_rows(sc, context, sector) if sector else [] if group in ("sector", "results")
                    else sn.group_rows(sc, context, group))
            nonlocal s, d, z
            if s not in bd.SORT_KEY:
                s, d = ("v", "desc") if group == "signal" else ("t", None)            # today's signals: the most traded first
            d = "desc" if d == "desc" else None
            if path == "/board" and group == "signal" and not (every or z):               # today's signals open on one size: the
                sizes = {r["symbol"]: size_of(r["metrics"]) for r in rows}                # chosen name's, or the largest that has any
                z = sizes.get(t) or next((k for k, _, _ in SIZES if k in sizes.values()), None)
            shown = bd.sort_rows([r for r in rows if z is None or size_of(r["metrics"]) == z], s, d, x)
            pick = t or (shown[0]["symbol"] if shown and path == "/board" else "")       # the desk opens on the first name
            return {"context": context, "counts": counts, "group": group, "sector": sector, "all_rows": rows, "rows": shown,
                    "ticker": pick or None, "row": sn.stock_row(sc, pick, context) if pick else None, "results": pr.report(sc)}
        ctx = self._snapshot_view(read) or {"context": None, "group": None}
        t = ctx.get("ticker")
        closed = closed_dates(self.settings.scanner_db)
        expected = expected_session(self._now(), closed)
        asof = ctx["context"]["asof"] if ctx["context"] else None
        watch, plan = set(self._watched()), None
        sc = self._scanner_ro()
        if sc is not None:
            try:
                ctx["method"], ctx["study"] = monitor.latest(sc), bs.latest(sc)
            finally:
                sc.close()
        if t and ctx.get("row") and "setup" in ctx["row"]["groups"]:
            plan = self._open_setup(t, expected.isoformat())
        tab = _q(q, "tab")
        fin = self._financials(t, ctx["row"]["metrics"], ctx["context"]["market"].get("valuation") or {}) if path == "/board" and ctx.get("row") else None
        ctx.update(args=(ctx["group"], t, s, d, x, ctx.get("sector")), size="all" if every else z, tab=tab if tab in dict(pn.TABS) else v.DEFAULT_TAB,
                   token=self.token, watch=watch, expected=expected.isoformat(),
                   behind=len(sessions_between(dt.date.fromisoformat(asof), expected, closed)) if asof else None,
                   plan_key=plan["plan_key"] if plan else None,
                   sector_min_names=self.settings.analysis.sector_min_names, session=self._source_session(),
                   session_warn_hours=self.settings.vnstock.session_warn_hours, key=self._source_key(),
                   channels=channel_overview(self.settings), rebased=rebase_notices(self.settings), backup=bk.backup_status(self.settings, self._now()), fin=fin, fin_source=self.settings.fundamentals.source)
        kw = {"msg": msg, "level": lvl, "extra_css": bd.CSS, "footer": False}
        if path == "/signals":
            return self._script_page("Tín hiệu", path, bd.signals_page(ctx), ctx["context"], **kw | {"extra_css": bd.TABLE_CSS})
        return self._script_page("Bàn theo dõi", path, bd.page(ctx), ctx["context"], chart=bool(ctx.get("row")), main_class="board", **kw)

    def _financials(self, t: str, m: dict, valuation: dict) -> dict | None:
        """Statements of `t` from fundamentals.sqlite (read-only), with metrics at the latest close, comments F01-F04 and the score.
        `valuation`: the sector medians of the snapshot."""
        s = self.settings
        found = sn.statements(s, t, m.get("close"))
        if found is None:
            return None
        fs, mets = found
        period, got = fu.as_of(fs)
        card = scorecard.card(fs, mets, self._today(), **scorecard.peers(valuation, t, m.get("icb"), fs.company_type))
        return {"fs": fs, "metrics": mets, "quarters": fu.quarters(fs), "notes": fu.comments(fs, mets, self._today()),
                "card": card, "ai": narrate.current(s.ai_notes, t, narrate.source(t, sector_name(m.get("icb")), card)),
                "period": period, "retrieved": got, "source": s.fundamentals.source or "fhsc"}

    def _api_board(self, q) -> Response:
        g = _q(q, "g", "all")
        if g not in bd.GROUP_NAMES:
            return _json(404, {"error": "unknown group"})
        def read(sc, c):
            out = {"context": {k: c[k] for k in ("session", "vintage", "asof", "state")} | {"scan": c["market"].get("scan")},
                   "group": g, "counts": sn.group_counts(sc, c)}
            return out | ({"sectors": c["market"].get("sectors", [])} if g == "sector" else {"rows": sn.group_rows(sc, c, g)})
        out = self._snapshot_view(read)
        return _json(200, out) if out else _json(404, {"error": "no snapshot; run `ai-scanner run`"})

    def _api_stock(self, q) -> Response:
        t = _ticker(q)
        out = self._snapshot_view(lambda sc, c: {"context": {k: c[k] for k in ("session", "vintage", "asof", "state")},
                                                 "row": sn.stock_row(sc, t, c)} if t else None)
        return _json(200, out) if out and out["row"] else _json(404, {"error": "not in the latest snapshot"})

    def _api_bars(self, q) -> Response:
        t = _ticker(q)
        try:
            n = max(0, min(int(_q(q, "n", "0") or 0), 10_000))
        except ValueError:
            n = 0
        if not t or not self.settings.crawl_db.exists():
            return _json(404, {"error": "no price data"})
        crawl = connect(self.settings.crawl_db, readonly=True)
        try:
            out = ch.payload(sn.bars_for(crawl, t), n or None, weekly_bars=_q(q, "w") == "1")
        finally:
            crawl.close()
        out["symbol"] = t
        out["lines"], out["fills"] = self._overlays(t)
        refs = out.pop("refs")
        if not {"entry", "stop"} & {x["kind"] for x in out["lines"]}:            # never two stop levels on one chart (F23.3)
            out["lines"] += refs
        return _json(200, out)

    def _overlays(self, t: str) -> tuple[list[dict], list[dict]]:
        """Horizontal lines (VND, exactly the stored values) and fill markers for the chart of `t`."""
        lines = []
        row = self._snapshot_view(lambda sc, c: sn.stock_row(sc, t, c))
        if row and row["metrics"].get("ceiling_vnd"):
            lines += [{"kind": "ceiling", "label": "Trần phiên tới", "price": row["metrics"]["ceiling_vnd"]},
                      {"kind": "floor", "label": "Sàn phiên tới", "price": row["metrics"]["floor_vnd"]}]
        plan = self._open_setup(t, expected_session(self._now(), closed_dates(self.settings.scanner_db)).isoformat())
        if plan:
            lines.append({"kind": "entry", "label": "Giá vào tối đa", "price": plan["entry_cap_vnd"]})
            if plan.get("stop_vnd"):
                lines.append({"kind": "stop", "label": "Cắt lỗ (kế hoạch mua)", "price": plan["stop_vnd"]})
        fills = []
        app = self._app_ro()
        if app is not None:
            try:
                trades = [x for x in hc.load_trades(app) if x.ticker == t]
                held = replay(trades).get(t)
                hp = load_plans(app).get(t)
            finally:
                app.close()
            fills = [{"d": x.trade_date.isoformat(), "side": x.side, "price": x.price_vnd, "qty": x.quantity} for x in trades]
            if held and held.quantity:
                if held.avg_cost_vnd is not None:
                    lines.append({"kind": "cost", "label": "Giá vốn", "price": round(held.avg_cost_vnd, 2)})
                if hp:
                    lines.append({"kind": "stop", "label": "Cắt lỗ", "price": hp.stop_vnd})
                    if hp.target_vnd:
                        lines.append({"kind": "target", "label": "Mục tiêu", "price": hp.target_vnd})
        return lines, fills

    # ------------------------------------------------------------------------------------------ pages
    def _p_holdings(self, q) -> str:
        held = monitor_holdings(self.settings, self._now())
        return book.holdings({"statuses": [x.as_dict() for x in held.statuses], "untracked": held.untracked_broker,
                              "today": self._today().isoformat(), "rebased": rebase_notices(self.settings)}, self.token)

    def _p_plans(self, q) -> str:
        sc, app = self._scanner_ro(), self._app_ro()
        rows = []
        try:
            if sc is not None:
                outcomes, fills = plan_store.owner_records(app)
                rows = [(p, plan_store.derive_status(p, outcomes, fills, self._today())) for p in plan_store.latest_plans(sc)[:60]]
        except Exception:                                          # noqa: BLE001 - tables not created yet
            rows = []
        finally:
            for x in (sc, app):
                if x is not None:
                    x.close()
        return book.plans({"rows": rows})

    def _p_backtest(self, q) -> str:
        sc, rows, status = self._scanner_ro(), [], None
        if sc is not None:
            try:
                rows = sc.execute("SELECT backtest_id, created_at, method, data_to, n_tried, summary_json FROM backtest_run "
                                  "ORDER BY backtest_id DESC LIMIT 12").fetchall()
                status = monitor.latest(sc)
            except sqlite3.DatabaseError:                          # scanner.sqlite older than v9
                rows = []
            finally:
                sc.close()
        runs = [dict(zip(("id", "created_at", "method", "data_to", "n_tried"), r)) | {"summary": json.loads(r[5])} for r in rows]
        text = report.render(runs[0]["summary"], n_tried=runs[0]["n_tried"], backtest_id=runs[0]["id"]) if runs else None
        return book.backtest({"runs": runs, "status": status, "text": text})

    def _p_inbox(self, q) -> str:
        show_all = _q(q, "all") == "1"
        digest, sc = None, self._scanner_ro()
        if sc is not None:
            try:
                digest = latest_digest(sc)
            except sqlite3.DatabaseError:                          # no run yet
                digest = None
            finally:
                sc.close()
        return book.inbox({"items": list_inbox(self.settings, include_acked=show_all), "all": show_all, "digest": digest}, self.token)

    def _p_journal(self, q) -> str:
        app = self._app_ro()
        trades, voided, links, notes, watch = [], set(), {}, [], []
        if app is not None:
            try:
                trades = [{"trade_id": t.trade_id, "trade_date": t.trade_date.isoformat(), "side": t.side, "ticker": t.ticker,
                           "quantity": t.quantity, "price_vnd": t.price_vnd, "fee_vnd": t.fee_vnd} for t in hc.load_trades(app, include_voided=True)]
                voided = {r[0] for r in app.execute("SELECT trade_id FROM trade_void")}
                links = {r[0]: json.loads(r[1]) for r in app.execute("SELECT trade_id, deviations_json FROM trade_plan_link")}
                notes = [{"session_date": r[0], "body": r[1]} for r in app.execute("SELECT session_date, body FROM journal_note ORDER BY note_id DESC LIMIT 100")]
                watch = hc.watchlist_tickers(app)
            finally:
                app.close()
        return book.journal({"today": self._today().isoformat(), "trades": trades, "voided": voided, "links": links, "notes": notes, "watch": watch}, self.token)

    def _p_system(self, q) -> str:
        s, now = self.settings, self._now()
        closed = closed_dates(s.scanner_db)
        fr = freshness_report(s.crawl_db, now, closed) if s.crawl_db.exists() else None
        notes = [("Chưa khai vốn: khối lượng trong kế hoạch mua hiện là 'chưa tính được'." if s.account.equity_vnd is None else
                  f"Đã khai vốn (ngày {s.account.as_of or 'không ghi: coi là cũ'})."),
                 "Phí và thuế dùng để tính khối lượng là giá trị tạm cho tới khi bạn nhập biểu phí của công ty chứng khoán (mục 10 của hướng dẫn).",
                 "Cảnh báo luôn vào Hộp thư trên máy này; các kênh điện thoại ở phần Báo qua điện thoại.",
                 f"Thư mục dữ liệu: {s.resolved_data_dir()}",
                 ("SQLite trên máy đã có bản vá WAL-reset." if sqlite_wal_reset_safe() else
                  "SQLite trên máy chưa có bản vá WAL-reset: đừng chạy hai bản công cụ cùng lúc.")]
        tasks = running_tasks(s, now)
        body = book.system({"freshness": fr.as_dict() if fr else None, "last_ingest": self._last_ingest(),
                            "backup": bk.backup_status(s, now), "backup_dir": str(bk.backup_root(s)), "scheduler": self.sched_text,
                            "settings_notes": notes, "tasks": tasks, "session": self._source_session(), "key": self._source_key(),
                            "channels": channel_overview(s)}, self.token)
        return body, ({"refresh_s": RELOAD_S} if tasks else {})

    # ------------------------------------------------------------------------------------------ actions (each returns a message)
    def _a_trade_add(self, f: dict) -> str:
        s = self.settings
        common = dict(known_symbols=hc.known_symbols(s.crawl_db), closed_dates=closed_dates(s.scanner_db), now=self._now(),
                      allow_unknown_ticker=f.get("allow_unknown") == "1")
        app = self._writer()
        try:
            if f.get("plan"):
                plan, st = plan_store.load_plan_status(s, app, f["plan"], self._today())
                r = hc.record_fill(app, plan, status=st, ticker=f.get("ticker", ""), trade_date=f.get("date", ""), quantity=f.get("qty"),
                                   price_vnd=f.get("price"), fee_vnd=f.get("fee"), note=f.get("note") or None, **common)
                dev = "; ".join(d["code"] for d in r.deviations)
                return (f"Đã ghi giao dịch {r.trade_id} theo kế hoạch." + (f" Khác kế hoạch: {dev}." if dev else "")
                        + (" Đã lưu cắt lỗ và hạn thoát." if r.plan_seeded else f" CHƯA lưu được cắt lỗ ({r.seed_error})."))
            tid = hc.add_trade(app, ticker=f.get("ticker", ""), side=f.get("side", ""), trade_date=f.get("date", ""), quantity=f.get("qty"),
                               price_vnd=f.get("price"), fee_vnd=f.get("fee"), tax_vnd=f.get("tax"), note=f.get("note") or None, **common)
            return f"Đã ghi giao dịch {tid}."
        finally:
            app.close()

    def _a_trade_void(self, f: dict) -> str:
        app = self._writer()
        try:
            tid = int(f.get("trade_id", "0") or 0)
            hc.void_trade(app, tid, f.get("reason", ""), now=self._now())
            return f"Đã hủy giao dịch {tid}."
        finally:
            app.close()

    def _a_plan_set(self, f: dict) -> str:
        app = self._writer()
        try:
            t = f.get("ticker", "").upper()
            pos = replay(hc.load_trades(app)).get(t)
            avg = pos.avg_cost_vnd if pos and pos.quantity else None
            pid = hc.set_plan(app, ticker=t, stop_vnd=f.get("stop"), target_vnd=f.get("target") or None,
                              time_exit_sessions=f.get("time_exit") or None, note=f.get("note") or None, avg_cost_vnd=avg, now=self._now())
            return f"Đã lưu mức cắt lỗ của {t} (bản {pid})." + ("" if avg else " Chưa có vị thế nào ở mã này.")
        finally:
            app.close()

    def _a_broker_set(self, f: dict) -> str:
        app = self._writer()
        try:
            hc.set_broker_position(app, ticker=f.get("ticker", ""), as_of=f.get("as_of", ""), quantity=f.get("qty"),
                                   sellable_quantity=f.get("sellable"), now=self._now())
            return f"Đã lưu số liệu của {f.get('ticker', '').upper()}."
        finally:
            app.close()

    def _a_plan_outcome(self, f: dict) -> str:
        app = self._writer()
        try:
            plan, _ = plan_store.load_plan_status(self.settings, app, f.get("key", ""), self._today())
            outcome = {"cancel": "CANCELLED", "skip_gap": "SKIPPED_GAP_UP", "skip": "SKIPPED_OTHER"}.get(f.get("action", ""))
            if outcome is None:
                raise hc.CommandError("chọn chuyện gì đã xảy ra")
            hc.record_plan_outcome(app, plan_key=plan["plan_key"], outcome=outcome, reason=f.get("reason") or None, now=self._now())
            return f"{plan['ticker']}: đã ghi. {book.PLAN_VI[outcome]}."
        finally:
            app.close()

    def _a_inbox_ack(self, f: dict) -> str:
        keys = [i["key"] for i in list_inbox(self.settings)] if f.get("key") == "all" else [f.get("key", "")]
        app = self._writer()
        try:
            n = hc.ack_events(app, [k for k in keys if k], now=self._now())
            return f"Đã đánh dấu đọc {n} mục. Không có gì bị xóa."
        finally:
            app.close()

    def _a_note_add(self, f: dict) -> str:
        app = self._writer()
        try:
            hc.add_journal_note(app, session_date=f.get("session", ""), body=f.get("body", ""), now=self._now())
            return "Đã lưu ghi chú."
        finally:
            app.close()

    def _a_watch_add(self, f: dict) -> str:
        app = self._writer()
        try:
            new = hc.watchlist_add(app, ticker=f.get("ticker", ""), note=f.get("note"), now=self._now())
            return "Đã thêm vào danh sách theo dõi." if new else "Đã có trong danh sách theo dõi."
        finally:
            app.close()

    def _a_rebase_ack(self, f: dict) -> str:
        app = self._writer()
        try:
            new = hc.rebase_ack(app, ticker=f.get("ticker", ""), rebase_date=f.get("date", ""), now=self._now())
            return "Đã đánh dấu đã xem." if new else "Đã đánh dấu từ trước."
        finally:
            app.close()

    def _a_watch_remove(self, f: dict) -> str:
        app = self._writer()
        try:
            return "Đã bỏ khỏi danh sách theo dõi." if hc.watchlist_remove(app, ticker=f.get("ticker", "")) else "Mã này không có trong danh sách theo dõi."
        finally:
            app.close()

    def _a_backup_now(self, f: dict) -> str:
        b = bk.backup_now(self.settings, self._now(), force=True)
        if b.status == "failed":
            raise bk.BackupError(f"Sao lưu lỗi: {b.message}")
        return f"Đã sao lưu ({b.status}): {b.message}."

    def _a_backup_drill(self, f: dict) -> str:
        r = bk.restore_drill(self.settings, self._now())
        if not r["passed"]:
            raise bk.BackupError("Diễn tập khôi phục KHÔNG ĐẠT: " + "; ".join(r["problems"])[:200])
        return "Diễn tập khôi phục đạt: bản sao mới nhất khôi phục được vào thư mục nháp, mở được và nâng cấp được."

    def _a_sched_check(self, f: dict) -> str:
        ok, detail = scheduling.task_status()
        self.sched_text = (f"Tác vụ '{scheduling.TASK_NAME}': {'đã đăng ký' if ok else f'chưa dùng được ({detail})'} "
                           f"(kiểm tra lúc {self._now().astimezone(VN_TZ):%H:%M %d/%m/%Y}).")
        return self.sched_text


# ------------------------------------------------------------------------------------------------ real server
def make_server(settings: Settings, port: int = 8765, now_fn=None) -> tuple[HTTPServer, App]:
    app = App(settings, now_fn, port)

    class Handler(BaseHTTPRequestHandler):
        server_version = "ais-ui"

        def _go(self, method: str) -> None:
            n = int(self.headers.get("Content-Length") or 0)
            body = self.rfile.read(n) if 0 < n <= MAX_BODY else b""
            r = app.handle(method, self.path, dict(self.headers.items()), body if n <= MAX_BODY else b"x" * (MAX_BODY + 1))
            self.send_response(r.status)
            for k, val in r.headers.items():
                self.send_header(k, val)
            self.send_header("Content-Length", str(len(r.body)))
            self.end_headers()
            if method != "HEAD":
                self.wfile.write(r.body)

        def do_GET(self):
            self._go("GET")

        def do_POST(self):
            self._go("POST")

        def log_message(self, *a):                                 # no request log: it would carry query strings
            pass

    server = HTTPServer(("127.0.0.1", port), Handler)
    app.port = server.server_port
    return server, app

