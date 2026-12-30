"""The one phone message of a run (spec v4 F11): pure functions, no database and no network.

`brief` is the structured summary stored inside the DIGEST event, so a message can be sent (or resent) later without
analysing again. Detail levels: 0 counts only; 1 adds tickers and states; 2 adds prices and the figures behind each state, so
a day without anything to do still says how the market, the filter, the strongest names and the watched names stand.
No level ever contains quantity, cost, profit and loss, equity or financial statements.
"""
from __future__ import annotations

import datetime as dt

from ai_stock_scanner.alerts.channels import MAX_TEXT
from ai_stock_scanner.analysis.commentary import num, pct
from ai_stock_scanner.analysis.factors import PCT_MIN
from ai_stock_scanner.analysis.features import size_of
from ai_stock_scanner.analysis.signals import SIGNALS
from ai_stock_scanner.backtest.signals import TEXT as PAST_VI
from ai_stock_scanner.holdings.ledger import ALARMS
from ai_stock_scanner.ingest.sessions import VN_TZ

OPEN_TIME = dt.time(9, 0)
STATE_VI = {"INVALIDATED": "đóng cửa dưới mức cắt lỗ", "EXIT_REVIEW": "cần xem xét thoát", "TAKE_PROFIT_REVIEW": "cần xem xét chốt lời",
            "INSUFFICIENT_DATA": "không đủ dữ liệu để đánh giá", "ENTRY_SETUP": "đạt thiết lập", "WEAKENING": "đang yếu đi",
            "WAIT": "chờ", "HELD": "đang nắm giữ"}
FOOTER = "Chỉ là phân tích, không phải khuyến nghị."
CAUTION_VI = {"WEAK_MARKET": "thị trường yếu hoặc chưa rõ trạng thái", "FILTER_DECAY": "backtest cho thấy bộ lọc đang SUY GIẢM"}
MARKET_VI = {"STRONGER": "MẠNH", "MIXED": "LẪN LỘN", "WEAKER": "YẾU"}
MAX_WATCH = 10
MAX_SIGNAL_NAMES = 6                  # per signal, the most traded first


def context(market: dict, rows: list[dict], method: dict | None, tickers: set[str]) -> dict:
    """The figures of the day: the market, how the filter is doing and the numbers of the names the message speaks of."""
    vni = next((x for x in market.get("strip") or [] if x["symbol"] == "VNINDEX"), {})
    return {"market": {k: market.get(k) for k in ("state", "vnindex_close", "vnindex_above_sma50", "breadth")} | {"chg": vni.get("chg_1d")},
            "excess": method["excess"]["mean"] if method and method["state"] == "DECAY" else None,
            "names": {r["symbol"]: {"close": round(m["close"] * 1000), "chg": m.get("chg_1d"), "ret20": m.get("ret_20"),
                                    "sma20": m.get("dist_sma_20"), "pct": m.get("score_pct")}
                      for r in rows if r["symbol"] in tickers and (m := r["metrics"]).get("close")}}


def signals_today(rows: list[dict], mine: set[str], study: dict) -> dict:
    """The signals of the newest close (spec v7 H2): of the owner's names, and of the other names of size "Lớn" and "Vừa" by
    signal, the most traded first, with what the signal was followed by in the past (`study`: backtest.signals.latest). They
    describe; they are not plans."""
    today = [(r["symbol"], r["metrics"]["signals"][-1]["code"], r["metrics"].get("value_vnd") or 0, size_of(r["metrics"]))
             for r in rows if "signal" in r["groups"]]
    by: dict[str, list[str]] = {}
    for t, code, _, size in sorted(today, key=lambda x: (-x[2], x[0])):
        if t not in mine and size in ("L", "V"):
            by.setdefault(code, []).append(t)
    return {"mine": [{"t": t, "code": c} for t, c, _, _ in sorted(today) if t in mine],
            "by": [{"code": c, "n": len(by[c]), "t": by[c][:MAX_SIGNAL_NAMES],
                    "past": {"label": study[c]["label"], "mean": study[c]["gross"]["mean"]} if c in study else None} for c in SIGNALS if c in by]}


def build_brief(*, session: str, vintage: int, statuses: list[dict], setups: list[dict], watch: list, freshness: dict,
                late: bool, run_at: str, needs_session: bool, key: dict | None, cautions: tuple[str, ...] = (), market: dict | None = None,
                rows: list[dict] = (), method: dict | None = None, study: dict | None = None) -> dict:
    def held(s):
        return {"t": s["ticker"], "state": s["state"], "close": s.get("mark_vnd"), "stop": s.get("stop_vnd")}
    figures = context(market or {}, rows, method, {p["ticker"] for p in setups} | {w.ticker for w in watch})
    mine = {s["ticker"] for s in statuses} | {w.ticker for w in watch}
    return figures | {
        "signals": signals_today(rows, mine, study or {}),
        "session": session, "vintage": vintage, "asof": freshness.get("latest_bar"), "stale": freshness.get("status") != "FRESH",
        "behind": freshness.get("sessions_behind"), "late": late, "run_at": run_at, "needs_session": needs_session,
        "alarms": [held(s) for s in statuses if s["state"] in ALARMS],
        "lacking": [s["ticker"] for s in statuses if s["state"] == "INSUFFICIENT_DATA"],
        "holds": [held(s) for s in statuses if s["state"] == "HOLD"],
        "setups": [{"t": p["ticker"], "cap": p["entry_cap_vnd"], "stop": p["stop_vnd"], "entry": p["entry_session"]} for p in setups],
        "cautions": list(cautions), "positions": len(statuses),
        "watch": [{"t": w.ticker, "state": w.new, "prev": w.prev, "changed": bool(w.emit), "close": figures["names"].get(w.ticker, {}).get("close")}
                  for w in watch if w.new not in ("REMOVED", "HELD")],
        "key_days": key["days_left"] if key and key.get("state") in ("SOON", "DUE") else None,
        "key_source": key["source"] if key else None}


def signature(b: dict) -> list:
    """What makes a second message of the same session worth sending."""
    return [b["stale"], b["needs_session"], sorted((a["t"], a["state"]) for a in b["alarms"]), sorted(b["lacking"]),
            sorted(s["t"] for s in b["setups"]), sorted((w["t"], w["state"]) for w in b["watch"] if w["changed"])]


def _d(iso: str | None) -> str:
    return f"{iso[8:10]}/{iso[5:7]}" if iso else "?"


def _p(v) -> str:
    return f"{int(v):,}".replace(",", ".") if v else "chưa có"


def _opens(entry: str) -> dt.datetime:
    return dt.datetime.combine(dt.date.fromisoformat(entry), OPEN_TIME, VN_TZ)


def _market(b: dict, full: bool) -> list[str]:
    m = b.get("market") or {}                                                 # absent in briefs stored before 2026-12-29
    if m.get("state") not in MARKET_VI or b["stale"]:
        return []
    line = f"THỊ TRƯỜNG {MARKET_VI[m['state']]}"
    if not full:
        return [line]
    return [line + f": VN-Index {num(m['vnindex_close'], 2)}" + (f" ({pct(m['chg'])})" if m["chg"] is not None else "")
            + f", {'trên' if m['vnindex_above_sma50'] else 'dưới'} trung bình 50 phiên; {pct(m['breadth'], 0, False)} số mã trên trung bình 20 phiên (TB20)."]


def _figures(b: dict, t: str, *, watched: bool = False) -> str:
    """" 17.800 (-3,0%): 20 phiên -11,2%, dưới TB20 9,1%"; a watched name shows its rank instead of the 20-session change, which
    is what it lacks. Empty when the brief has no figures of the name."""
    x = (b.get("names") or {}).get(t)
    if not x:
        return ""
    parts = [f"20 phiên {pct(x['ret20'])}"] if x["ret20"] is not None and not watched else []
    if x["sma20"] is not None:
        parts.append(f"{'trên' if x['sma20'] > 0 else 'dưới'} TB20 {pct(abs(x['sma20']), sign=False)}")
    if watched:
        parts.append(f"mạnh hơn {int(x['pct'])}% số mã" if x["pct"] is not None else "không được xếp hạng")
    return f" {_p(x['close'])}" + (f" ({pct(x['chg'])})" if x["chg"] is not None else "") + (": " + ", ".join(parts) if parts else "")


def _signals(b: dict) -> list[str]:
    s = b.get("signals") or {}                                                # absent in briefs stored before spec v7
    if b["stale"] or not (s.get("mine") or s.get("by")):
        return []
    out = [f"TÍN HIỆU GIÁ ({len(s['mine']) + sum(x['n'] for x in s['by'])}), chỉ để quan sát, không phải kế hoạch mua"]
    if s["mine"]:
        out.append("• Mã của bạn: " + "; ".join(f"{x['t']} {SIGNALS[x['code']].name.lower()}" for x in s["mine"]))
    for x in s["by"]:
        p = x.get("past")
        out.append(f"• {SIGNALS[x['code']].name} ({x['n']}): {', '.join(x['t'])}" + (", ..." if x["n"] > len(x["t"]) else "")
                   + (f". Quá khứ: {PAST_VI[p['label']].lower()} ({pct(p['mean'])} sau 10 phiên)" if p else ""))
    return out


def _caution(b: dict, full: bool) -> list[str]:
    codes = [c for c in b.get("cautions") or () if c != "WEAK_MARKET" or not _market(b, full)]     # the market line says it already
    if not codes:
        return []
    lag = f" (gần đây mỗi lệnh kém mức trung bình {pct(-b['excess'], sign=False)})" if full and (b.get("excess") or 0) < 0 else ""
    return ["Thận trọng: " + "; ".join(CAUTION_VI[c] + (lag if c == "FILTER_DECAY" else "") for c in codes) + "."]


def render(b: dict, *, level: int, now: dt.datetime, missed: list[dict] = (), update: bool = False, maybe_duplicate: bool = False) -> str:
    """`missed`: HIGH holding events of earlier sessions that never got out, as {t, state, session}."""
    setups = [s for s in b["setups"] if now < _opens(s["entry"])]        # after that open an entry price only invites chasing
    opened = [s for s in b["setups"] if s not in setups]
    changed = [w for w in b["watch"] if w["changed"] and not (b["late"] and w["state"] == "ENTRY_SETUP")]
    blocked = b["stale"] or b["needs_session"]
    todo = b["alarms"] or b["lacking"] or setups or changed or missed
    tag = "[CẦN BẠN XỬ LÝ]" if blocked else "[CẦN XEM]" if todo else "[KHÔNG CÓ VIỆC]"
    head = [f"{tag} Phiên {_d(b['session'])}" + (" (cập nhật)" if update else "")]
    if maybe_duplicate:
        head.append("(Tin gửi lại, có thể trùng)")
    if b["late"]:
        head.append(f"TRỄ: phân tích lúc {b['run_at']}")
    if b["needs_session"]:
        head.append("Nguồn giá cần bạn xử lý (thường là mở phiên bằng OTP trên máy), rồi chạy lại.")
    if b["stale"]:
        head.append(f"Giá CŨ (tới {_d(b['asof'])}" + (f", trễ {b['behind']} phiên" if b.get("behind") else "")
                    + "). Kết quả hôm nay KHÔNG dùng được.")
    body: list[str] = []
    if level == 0:
        for n, what in ((len(b["alarms"]), "vị thế cần xem xét"), (len(b["lacking"]), "vị thế không đủ dữ liệu"),
                        (len(missed), "cảnh báo vị thế của phiên trước chưa gửi được"), (len(setups), "thiết lập mua đang mở"),
                        (len(changed), "mã theo dõi đổi trạng thái")):
            if n:
                body.append(f"{n} {what}")
    else:
        full = level >= 2
        body += _market(b, full)
        if b["alarms"]:
            body.append(f"VỊ THẾ CẦN XEM ({len(b['alarms'])})")
            body += [f"• {a['t']}: {STATE_VI[a['state']]}" + (f"; giá {_p(a['close'])}, cắt lỗ {_p(a['stop'])}" if full else "")
                     for a in b["alarms"]]
        if b["lacking"]:
            body.append(f"KHÔNG ĐỦ DỮ LIỆU: {', '.join(b['lacking'])}")
        if missed:
            body.append("CHƯA GỬI ĐƯỢC TRƯỚC ĐÓ")
            body += [f"• {m['t']} phiên {_d(m['session'])}: {STATE_VI.get(m['state'], m['state'])}" for m in missed]
        if setups:
            body.append(f"THIẾT LẬP MUA ({len(setups)}), để xem xét")
            body += _caution(b, full)
            body += [f"• {s['t']} phiên {_d(s['entry'])}" + (f": tối đa {_p(s['cap'])}, cắt lỗ {_p(s['stop'])}" if full else "")
                     + (f"\n  {s['t']}{x}" if full and (x := _figures(b, s["t"])) else "") for s in setups]
            body.append("Giá mở cửa vượt mức tối đa thì bỏ qua, không mua đuổi.")
        if opened:
            body.append(f"MÃ MẠNH NHẤT ({len(opened)}), chỉ để theo dõi: phiên {_d(opened[0]['entry'])} đã mở cửa, không còn giá vào.")
            body += _caution(b, full)
            body += [f"• {s['t']}" + (_figures(b, s["t"]) if full else "") for s in opened]
        if changed:
            body.append(f"THEO DÕI ĐỔI TRẠNG THÁI ({len(changed)})")
            body += [f"• {w['t']}: {STATE_VI.get(w['state'], w['state'])}" + (f"; giá {_p(w['close'])}" if full and w["close"] else "")
                     for w in changed]
        body += _signals(b)
        if full and b["holds"]:
            body.append(f"ĐANG NẮM, CHƯA CÓ TÍN HIỆU ({len(b['holds'])})")
            body += [f"• {h['t']}: giá {_p(h['close'])}, cắt lỗ {_p(h['stop'])}" for h in b["holds"]]
        if full and b.get("positions") == 0:
            body.append("VỊ THẾ: sổ trên máy chưa ghi vị thế nào.")
        names = b.get("names") or {}
        rest = sorted((w for w in b["watch"] if not w["changed"]), key=lambda w: -((names.get(w["t"]) or {}).get("pct") or -1))
        if full and rest and not b["stale"]:
            ready = sum(w["state"] == "ENTRY_SETUP" for w in rest)
            body.append(f"THEO DÕI ({len(rest)}): " + (f"{ready} mã" if ready else "chưa mã nào")
                        + f" đạt điều kiện (giá trên TB20 và mạnh hơn {PCT_MIN:.0f}% số mã)")
            body += [f"• {w['t']}" + (_figures(b, w["t"], watched=True) or f": {STATE_VI.get(w['state'], w['state'])}") for w in rest[:MAX_WATCH]]
    if not body and not blocked:
        body.append("Đã phân tích xong, không có thay đổi cần xem.")
    tail = [] if b["stale"] else [f"Dữ liệu: mới, tới {_d(b['asof'])}."]
    if b.get("key_days") is not None:
        tail.append(f"Khóa {str(b['key_source']).upper()} " + (f"còn {b['key_days']} ngày." if b["key_days"] > 0 else "đã hết hạn."))
    tail.append(FOOTER)
    if level:                                                                  # an empty line before every block
        body = [("\n" if x.split()[0].isupper() else "") + x for x in body]
        tail[0] = "\n" + tail[0]
    return _fit(head, body, tail)


def _fit(head: list[str], body: list[str], tail: list[str]) -> str:
    """Drop lines from the end of the body (the least urgent) until the message fits; say how many were dropped."""
    cut = 0
    while True:
        more = [f"... và {cut} dòng nữa, xem trên máy."] if cut else []
        text = "\n".join(head + body[:len(body) - cut] + more + tail)
        if len(text) <= MAX_TEXT or cut >= len(body):
            return text
        cut += 1


def render_reminder(ses: dict, now: dt.datetime) -> str:
    src = str(ses["source"]).upper()
    before = now.astimezone(VN_TZ).time() < dt.time(15, 40)
    first = (f"Phiên {src} đã hết hạn." if ses["state"] == "EXPIRED" else
             f"Phiên {src} hết hạn lúc {ses['expires_at'][11:16]} {_d(ses['expires_at'][:10])}.")
    return "\n".join(["[CẦN BẠN XỬ LÝ] " + first, "Mở phiên mới bằng OTP trên máy"
                      + (" trước 15:40 để có giá hôm nay." if before else ", rồi chạy lại phân tích để có giá hôm nay.")])
