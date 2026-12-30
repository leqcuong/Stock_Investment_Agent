"""World context for the daily run, through vnstock into data/world.json (spec v7 F26, v8 F28): foreign flow of the VN-Index,
Asian and US indices, gold, oil and the dollar index. About 25 seconds; shown on the screens with each figure's own date, never
used by the filter.

An item that cannot be read is left out and its error code kept: the screens show "—" and the daily run goes on. The file is
replaced as a whole. The codes were tried on the source on 2026-12-29 (`Reference("fhsc").index.list()`, `.commodity.list()`).

Habits of the source corrected here (seen 2026-12-29): the world indices are stamped one day early (sessions on Sunday, none on
Friday), and oil, gold and the Nikkei have a short extra Sunday bar. A bar of today is still moving, so only earlier days count,
except for the Asian indices once their sessions are over.

Reading the source needs the owner's Open API key, stored with `vnstock keys set fhsc`; this script never reads or prints it.
Run with the vnstock venv (the app does this in `ai-scanner refresh`):
  & "$HOME\\.venv\\Scripts\\python.exe" -X utf8 scripts\\context\\fetch.py --source fhsc --out data\\world.json
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import os
from pathlib import Path

DAYS = 20                                 # calendar days asked for: enough for two closes and to see the date habit
VN = dt.timezone(dt.timedelta(hours=7))
ASIA_CLOSED = dt.time(16, 0)              # in Vietnam; Hong Kong, the last of them, closes at 15:00
WORLD = (("N225", "asia"), ("KS11", "asia"), ("HSI", "asia"), ("SSEC", "asia"), ("SPX", "index"), ("IXIC", "index"), ("DJI", "index"),
         ("XAU", "commodity"), ("BZ", "commodity"), ("CL", "commodity"), ("DXY", "index"))
FLOW_SESSIONS = 10                        # sessions of foreign flow kept


def bars(df) -> list[tuple[dt.date, float]]:
    """[(date, close)] oldest first, without missing closes."""
    out = {}
    for r in df.to_dict("records"):
        c = r["close"]
        if c is not None and not math.isnan(float(c)) and float(c) > 0:
            out[dt.date.fromisoformat(str(r["time"])[:10])] = float(c)
    return sorted(out.items())


def true_days(rows: list[tuple[dt.date, float]], kind: str) -> list[tuple[dt.date, float]]:
    """The rows on their real session dates; raises when an index has dates that one day of shift does not explain."""
    if kind == "commodity":
        return [r for r in rows if r[0].weekday() < 5]
    if any(d.weekday() >= 5 for d, _ in rows):
        rows = [(d, c) for d, c in ((d + dt.timedelta(days=1), c) for d, c in rows) if d.weekday() != 6]
        if any(d.weekday() >= 5 for d, _ in rows):
            raise ValueError("dates")
    return rows


def world_item(code: str, kind: str, df, now: dt.datetime) -> dict:
    """`spark`: the closes of the window, oldest first."""
    now = now.astimezone(VN)
    end = now.date() if kind == "asia" and now.time() >= ASIA_CLOSED else now.date() - dt.timedelta(days=1)
    rows = [r for r in true_days(bars(df), kind) if r[0] <= end]
    (_, before), (d, close) = rows[-2:]
    return {"code": code, "d": d.isoformat(), "close": round(close, 2), "chg": round(close / before - 1, 6),
            "spark": [round(c, 2) for _, c in rows]}


def foreign(df, today: dt.date) -> dict:
    """The newest session, and the net value of the last FLOW_SESSIONS, oldest first."""
    rows = sorted(((str(r["time"])[:10], *(float(r[f"foreign_{k}_value"]) for k in ("net", "buy", "sell"))) for r in df.to_dict("records")
                   if r["foreign_net_value"] is not None and not math.isnan(float(r["foreign_net_value"]))), key=lambda r: r[0])
    rows = [r for r in rows if r[0] <= today.isoformat()]
    d, net, buy, sell = rows[-1]
    return {"d": d, "net_vnd": round(net), "buy_vnd": round(buy), "sell_vnd": round(sell),
            "history": [[r[0], round(r[1])] for r in rows[-FLOW_SESSIONS:]]}


def collect(market, now: dt.datetime) -> dict:
    today = now.astimezone(VN).date()
    start = (today - dt.timedelta(days=DAYS)).isoformat()
    out = {"fetched_at": now.astimezone(VN).isoformat(timespec="seconds"), "foreign": None, "items": [], "errors": {}}

    def attempt(code, f):
        try:
            return f()
        except Exception as exc:                           # one bad item must not lose the others; the class name says enough
            out["errors"][code] = str(getattr(exc, "code", "") or type(exc).__name__)[:60]
            return None
    out["foreign"] = attempt("FOREIGN", lambda: foreign(market.index("VNINDEX").foreign_flow(start=start), today))
    for code, kind in WORLD:
        item = attempt(code, lambda: world_item(code, kind, market.commodity(code).ohlcv(start=start) if kind == "commodity"
                                                else market.index(code, scope="global").history(start=start), now))
        if item:
            out["items"].append(item)
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--source", choices=("fhsc",), required=True)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args(argv)
    from vnstock import Market                              # imported late so tests need no vnstock
    got = collect(Market(a.source), dt.datetime.now(dt.timezone.utc))
    tmp = a.out.with_suffix(".tmp")
    tmp.write_text(json.dumps(got, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, a.out)
    print(f"context: {len(got['items'])} of {len(WORLD)} world figures, foreign flow {'ok' if got['foreign'] else 'missing'}"
          + (f"; errors {got['errors']}" if got["errors"] else ""))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
