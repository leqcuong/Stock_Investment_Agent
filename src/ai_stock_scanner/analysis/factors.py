"""The filter (spec v6 F18, ADR-013, ADR-014): the ranking score, the risk rules, the choice of names and the market gate.

LIVE is the rule the daily run uses; a backtest replays it and its variants through the same `rank`, `select` and `plan_limit`.
The live rule ranks by RS20 and only warns: about a weak market and about the risk rules a name breaks (owner, ADR-014). The MF-v1 score below
failed the criteria of spec v6 6.4 on 2026-12-29 and the market gate those of E2; both stay so that every backtest keeps
comparing them on new sessions.

MF-v1, a 0-100 score from three groups:
Pure functions over one session's eligible names. The daily run and the backtest call the same code, and neither passes a
database: what a caller hands over is all that is known on that session.

  technical   T1 return from 120 to 20 sessions ago     T2 closeness to the 52-week high
  sector      N1 median 60-session return of the sector's eligible names (ICB level 2), the same for all of them
  financial   F1 earnings yield (parent profit of 4 quarters / market value)     F2 quality: the share of the seven
              F signals that hold; for banks, brokers and insurers ROE, ranked among themselves
Each factor becomes a percentile among the eligible names, a group is the mean of its factors, the score the plain mean of
the groups. A group that cannot be computed counts 50 and is flagged; it never removes a name.

Every number here belongs to the version in METHOD: changing one means a new version, so they are not settings. All are
EXPERIMENTAL: no study tested this combination (spec v6 2.2).
"""
from __future__ import annotations

import statistics
from dataclasses import dataclass

from ai_stock_scanner.analysis.features import YEAR_SESSIONS, percentiles
from ai_stock_scanner.analysis.fundamentals import FINANCIAL_TYPES

GROUPS = ("tech", "sector", "fin")
PCT_MIN = 90.0
MAX_ATR_PCT = 0.12              # X3: the widest default stop (sizing.stop_max_pct) could not hold a normal day's range
MAX_ATR_ABOVE_SMA20 = 4.0       # X5
SECTOR_MIN_NAMES = 5
MIN_PEERS = 5                   # fewer financial firms with a ROE: no F2 for them
MIN_F_SIGNALS = 5               # of the seven
NEUTRAL = 50.0
MAX_PLANS = {"STRONGER": 5, "MIXED": 3, "WEAKER": 0, "UNKNOWN": 0}      # owner decision E2; unknown = no new plan
EXCLUSIONS = ("X1_LOSS", "X2_NEG_EQUITY", "X3_VOLATILE", "X4_CEILING", "X5_EXTENDED")


@dataclass(frozen=True)
class Rule:
    """One way to pick: the score, the exclusion rules and whether the market gate limits the number of plans."""
    score: str                                    # "rs20" (20-session strength against VNINDEX) or "mf"
    groups: tuple[str, ...] = GROUPS
    exclude: tuple[str, ...] = EXCLUSIONS
    gate: bool = True


METHOD, LIVE = "RS20-SMA20", Rule("rs20", (), (), gate=False)     # the daily run (ADR-014); stored with every run, plan and backtest


def parameters() -> dict:
    """Everything that defines the version, for the run record."""
    return {"method": METHOD, "pct_min": PCT_MIN, "max_atr_pct": MAX_ATR_PCT, "max_atr_above_sma20": MAX_ATR_ABOVE_SMA20,
            "sector_min_names": SECTOR_MIN_NAMES, "min_peers": MIN_PEERS, "min_f_signals": MIN_F_SIGNALS, "max_plans": MAX_PLANS}


def exclusions(m: dict, fin: dict | None) -> list[str]:
    """Codes of the risk rules the name breaks. A value that is not known breaks nothing."""
    out = []
    if fin and fin.get("np_ttm") is not None and fin["np_ttm"] <= 0:
        out.append("X1_LOSS")
    if fin and fin.get("equity") is not None and fin["equity"] <= 0:
        out.append("X2_NEG_EQUITY")
    if m.get("atr14_pct") is not None and m["atr14_pct"] > MAX_ATR_PCT:
        out.append("X3_VOLATILE")
    if m.get("at_ceiling"):
        out.append("X4_CEILING")
    if None not in (m.get("sma_20"), m.get("atr14")) and m["close"] > m["sma_20"] + MAX_ATR_ABOVE_SMA20 * m["atr14"]:
        out.append("X5_EXTENDED")
    return out


def earnings_yield(m: dict, fin: dict | None) -> float | None:
    """Parent profit of four quarters over the market value, which is the source's last year-end value moved by the
    adjusted price since (`ref_close` = the adjusted close of that year end). None when any part is missing."""
    if not fin or None in (fin.get("np_ttm"), fin.get("mcap"), fin.get("ref_close")) or fin["mcap"] <= 0 or fin["ref_close"] <= 0:
        return None
    return fin["np_ttm"] / (fin["mcap"] * m["close"] / fin["ref_close"])


def _sector(elig: dict[str, dict]) -> dict[str, float]:
    """Leaving the name itself out would score a sector's strong names below its weak ones: without it the median falls."""
    by: dict[str, list[str]] = {}
    for s, m in elig.items():
        if m.get("icb") and m.get("ret_60") is not None:
            by.setdefault(m["icb"], []).append(s)
    return {s: med for names in by.values() if len(names) >= SECTOR_MIN_NAMES
            for med in [statistics.median(elig[x]["ret_60"] for x in names)] for s in names}


def factor_percentiles(elig: dict[str, dict], fin: dict[str, dict | None]) -> dict[str, dict[str, float]]:
    """{factor: {symbol: percentile}}; a name is missing where its factor cannot be computed."""
    t1 = percentiles({s: m["ret_120_20"] for s, m in elig.items() if m.get("ret_120_20") is not None})
    t2 = percentiles({s: m["close"] / m["hi_52w"] for s, m in elig.items()
                      if m.get("sessions_52w", 0) >= YEAR_SESSIONS and m.get("hi_52w")})
    n1 = percentiles(_sector(elig))
    ey = {s: y for s, m in elig.items() if (y := earnings_yield(m, fin.get(s))) is not None}
    f1 = {s: p if ey[s] > 0 else 0.0 for s, p in percentiles(ey).items()}
    facts = {s: fin[s] for s in elig if fin.get(s)}
    roe = {s: f["roe"] for s, f in facts.items() if f["type"] in FINANCIAL_TYPES and f.get("roe") is not None}
    quality = {s: f["f_pass"] / f["f_n"] for s, f in facts.items()
               if f["type"] not in FINANCIAL_TYPES and f.get("f_n", 0) >= MIN_F_SIGNALS}
    f2 = percentiles(quality) | (percentiles(roe) if len(roe) >= MIN_PEERS else {})
    return {"t1": t1, "t2": t2, "n1": n1, "f1": f1, "f2": f2}


def group_scores(elig: dict[str, dict], fin: dict[str, dict | None]) -> dict[str, dict]:
    """{symbol: {tech, sector, fin (0-100 or None), flags, excluded}} over the eligible names of one session."""
    t1, t2, n1, f1, f2 = factor_percentiles(elig, fin).values()
    out = {}
    for s, m in elig.items():
        def mean(*parts):
            vals = [p[s] for p in parts if s in p]
            return sum(vals) / len(vals) if vals else None
        g = {"tech": mean(t1, t2), "sector": mean(n1), "fin": mean(f1, f2)}
        known = fin.get(s)
        flags = (["TECH_SHORT_HISTORY"] if s not in t1 or s not in t2 else []) + (["SECTOR_SMALL"] if g["sector"] is None else [])
        flags += (["FIN_UNKNOWN"] if not known or known.get("np_ttm") is None or known.get("equity") is None
                  else ["FIN_PARTIAL"] if s not in f1 or s not in f2 else [])
        out[s] = g | {"flags": flags, "excluded": exclusions(m, known)}
    return out


def combine(gs: dict[str, dict], groups: tuple[str, ...] = GROUPS) -> dict[str, tuple[float, float]]:
    """{symbol: (score, percentile)} from the group scores; `groups` lets the backtest leave one out."""
    score = {s: round(sum(NEUTRAL if g[k] is None else g[k] for k in groups) / len(groups), 4) for s, g in gs.items()}
    return {s: (score[s], round(p, 2)) for s, p in percentiles(score).items()}


def rank(elig: dict[str, dict], gs: dict[str, dict], rule: Rule = LIVE) -> dict[str, tuple[float, float]]:
    """{symbol: (score, percentile)} of the eligible names under `rule`."""
    return {s: (m["rs20"], m["rs20_pct"]) for s, m in elig.items()} if rule.score == "rs20" else combine(gs, rule.groups)


def plan_limit(state: str, max_plans: int, rule: Rule = LIVE) -> int:
    """How many plans one session may make in this market state."""
    return min(max_plans, MAX_PLANS[state]) if rule.gate else max_plans


def select(elig: dict[str, dict], gs: dict[str, dict], ranked: dict[str, tuple[float, float]],
           exclude: tuple[str, ...] = EXCLUSIONS) -> list[str]:
    """Candidates, best first (ties by symbol): percentile, close above SMA20 and no exclusion rule broken."""
    ok = [s for s, (_, pct) in ranked.items() if pct >= PCT_MIN and elig[s].get("sma_20") is not None
          and elig[s]["close"] > elig[s]["sma_20"] and not set(gs[s]["excluded"]) & set(exclude)]
    return sorted(ok, key=lambda s: (-ranked[s][0], s))
