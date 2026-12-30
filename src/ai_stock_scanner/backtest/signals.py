"""What each price signal was worth in the past (spec v7 F24): every signal of analysis/signals.py on every eligible name, bought
and sold by the rules of backtest/engine.py, next to the mean of all eligible names of the same session.

Two figures per signal and filter level. `gross`: before any cost, like for like with that mean: does the name do better or
worse than others after the signal? `net`: the same after fees, tax and slippage: would buying it have paid? The label was fixed
before the measurement and is read on the development segments only:
  EDGE      the 95% interval of `net` is above zero, and at least 4 of the 6 segments are positive
  WORSE     the 95% interval of `gross` is below zero (`net` would call any random pick worse, for its costs alone)
  UNPROVEN  anything else, also with fewer than MIN_SESSIONS sessions
Several combinations are judged at once, so one of them can pass by luck: a label changes no ranking and makes no plan.
"""
from __future__ import annotations

import json
import sqlite3
import statistics

from ai_stock_scanner.analysis import signals as sg
from ai_stock_scanner.analysis.commentary import num, pct
from ai_stock_scanner.backtest import stats as st
from ai_stock_scanner.backtest.engine import HOLD_SESSIONS, Data, Result, trade
from ai_stock_scanner.plans.results import net_return

MIN_SESSIONS = 100
TEXT = {"EDGE": "Có lợi thế", "WORSE": "Kém trung bình", "UNPROVEN": "Chưa có bằng chứng"}
# what differs: a falling signal is shown at every level, and S_BREAK and S_PULL already ask for what "Chặt" adds to "Vừa"
COMBINATIONS = [(code, level) for code, s in sg.SIGNALS.items() for level, _ in sg.LEVELS[:1 if not s.rising else 2 if code in ("S_BREAK", "S_PULL") else 3]]


def label(gross: dict, net: dict, segments: list[float | None]) -> str:
    if net["n"] < MIN_SESSIONS or net["lo"] is None or gross["hi"] is None:
        return "UNPROVEN"
    if net["lo"] > 0 and len(segments) == st.SEGMENTS and sum(x is not None and x > 0 for x in segments) >= 4:
        return "EDGE"
    return "WORSE" if gross["hi"] < 0 else "UNPROVEN"


def measure(res: Result, data: Data, fees, venue: str = "HOSE") -> dict:
    """{version, combinations, zones: {zone: {code: {level: {trades, gross, net, segments, label}}}}}. Only the development zone
    has segments and a label; a combination without a trade in a zone is absent there."""
    marks = {sym: {m["d"]: m for m in sg.marks(s.px)} for sym, s in data.stocks.items()}
    at = {d: i for i, d in enumerate(data.dates)}
    per: dict[tuple[str, str], dict[str, list[tuple[float, float]]]] = {k: {} for k in COMBINATIONS}
    for day in res.dates:
        base = res.benchmark[day].get(venue)
        for sym in res.names[day] if base is not None else ():
            m = marks[sym].get(day)
            t = trade(data, sym, at[day]) if m else None
            if t is None or t["venue"] != venue or t["status"] not in st.BOUGHT:
                continue
            pair = (t["gross"] - base, net_return(t["open_entry"], t["open_exit"], fees, st.BASE_SLIPPAGE) - base)
            for level in m["levels"]:
                if (m["code"], level) in per:
                    per[m["code"], level].setdefault(day, []).append(pair)
    segs = st.segments(res.dates)
    out: dict = {"version": sg.VERSION, "combinations": len(COMBINATIONS), "zones": {}}
    for (code, level), days in per.items():
        for z in ("development", "seen", "fresh"):
            mine = {d: v for d, v in days.items() if st.zone(d) == z}
            if not mine:
                continue
            gross, net = (st.newey_west([statistics.fmean(p[k] for p in v) for v in mine.values()]) for k in (0, 1))
            r = {"trades": sum(map(len, mine.values())), "gross": gross, "net": net}
            if z == "development":
                r["segments"] = [statistics.fmean(x) if (x := [statistics.fmean(p[1] for p in mine[d]) for d in s if d in mine]) else None for s in segs]
                r["label"] = label(gross, net, r["segments"])
            out["zones"].setdefault(z, {}).setdefault(code, {})[level] = r
    return out


def latest(conn: sqlite3.Connection) -> dict:
    """{code: the development figures of the level "Lỏng"} from the newest backtest that measured this version; {} when none did."""
    try:
        r = conn.execute("SELECT json_extract(summary_json,'$.signals.zones.development') FROM backtest_run WHERE "
                         "json_extract(summary_json,'$.signals.version')=? ORDER BY backtest_id DESC LIMIT 1", (sg.VERSION,)).fetchone()
    except sqlite3.DatabaseError:                    # scanner.sqlite older than v9
        return {}
    return {code: levels["L"] for code, levels in json.loads(r[0]).items()} if r and r[0] else {}


def past(r: dict | None) -> str:
    """One sentence: what the signal was followed by."""
    if not r or r["gross"]["mean"] is None:
        return "Chưa đo kết quả quá khứ của tín hiệu này."
    mean = r["gross"]["mean"]
    text = (f"{HOLD_SESSIONS} phiên sau đó {'hơn' if mean >= 0 else 'kém'} trung bình {pct(abs(mean), sign=False)} trước chi phí "
            f"({num(r['trades'], 0)} lần)")
    return {"WORSE": f"Quá khứ kém trung bình: {text}.",
            "EDGE": f"Quá khứ có lợi thế: {text}; sau chi phí vẫn hơn {pct(r['net']['mean'], sign=False)}.",
            "UNPROVEN": f"Chưa có bằng chứng: {text}, chưa phân biệt được với may rủi."}[r["label"]]


def render(s: dict) -> list[str]:
    """The section of the report, one line per combination and zone."""
    zones = {"development": "PHÁT TRIỂN", "seen": "ĐÃ XEM", "fresh": "MỚI"}
    out = ["", f"TÍN HIỆU GIÁ ({s['version']}), HOSE: vượt trội sau {HOLD_SESSIONS} phiên so với trung bình mã đủ điều kiện. Đo {s['combinations']} tổ hợp cùng lúc, "
           "nên một tổ hợp đẹp có thể là may mắn. Không tín hiệu nào sinh kế hoạch mua."]
    for z, codes in s["zones"].items():
        out.append(f"  {zones[z] + ', nhãn / mức':<28}{'trước phí':>10}{'khoảng 95%':>18}{'sau phí':>9}{'phiên':>7}{'lần':>7}" + ("  kết luận" if z == "development" else ""))
        for code, level in COMBINATIONS:
            r = codes.get(code, {}).get(level)
            if r is None:
                continue
            g, sig = r["gross"], sg.SIGNALS[code]
            band = "n/a" if g["lo"] is None else f"{pct(g['lo'], 2)}..{pct(g['hi'], 2)}"
            out.append(f"  {sig.name + (' / ' + dict(sg.LEVELS)[level] if sig.rising else ''):<28}{pct(g['mean'], 2):>10}{band:>18}{pct(r['net']['mean'], 2):>9}"
                       f"{g['n']:>7}{r['trades']:>7}" + (f"  {TEXT[r['label']]}" if "label" in r else "  (ít phiên, chưa đọc được)" if g["n"] < MIN_SESSIONS else ""))
    return out
