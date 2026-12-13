"""Plain-text rendering of buy plans. Wording rules (R06, R11): a plan is a conditional setup for review; never "top pick",
never an expected gain or a probability; unknown stays "cannot be assessed", never a number."""
from __future__ import annotations

REASON_TEXT = {
    "EQUITY_UNKNOWN": "your equity is not set in the settings (account.equity_vnd)",
    "ACCOUNT_STALE": "the account snapshot is missing a date (account.as_of) or is older than 3 days",
    "DEBT_UNKNOWN": "your debt is not set (account.debt_vnd; use 0 if you have none)",
    "PRICE_STALE": "the latest price bar is not current",
    "PRICE_BASIS_NOT_RAW": "the price basis is not raw",
    "NO_STOP": "the plan has no stop",
    "NO_TURNOVER": "there are fewer than 20 sessions of volume, so liquidity is unknown",
    "HOLDINGS_NOT_IMPORTED": "your holdings are not known",
    "CASH_STATE_UNKNOWN": "your cash is not set (account.cash_vnd)",
    "THEME_MAP_MISSING": "a sector code is missing for this or a held name",
    "STALE_MARK": "a held position has an old price",
    "MARK_UNKNOWN": "a held position has no price",
    "POSITION_STOP_UNKNOWN": "a held position has no stop, so total open risk is unknown (set one with `plan`)",
    "DRAWDOWN_STATE_UNKNOWN": "the drawdown state is unknown",
    "LIQ_BASIS_NOT_MATCHED_TURNOVER": "volume is vendor total volume, not confirmed matched volume (size is provisional)",
    "UNSETTLED_EXCLUDED": "unsettled proceeds were left out (size is provisional)",
    "EQUITY_COMPONENT_MISMATCH": "your equity differs from cash plus holdings by more than 0.5% (size is provisional)",
    "STRESS_VOL_UNKNOWN": "volatility history is short, so the stress shock uses the limit-down chain alone (provisional)",
    "STOP_NOT_BELOW_ENTRY": "the stop is not below the entry",
}
LIMIT_TEXT = {"HELD_NAME": "you already hold this name", "PLANNED": "planned-loss limit", "STRESS": "stress-loss limit",
              "CASH": "available cash", "NAME": "single-name cap", "SECTOR": "theme cap", "LIQUIDITY": "liquidity (volume)",
              "HEAT": "total open-risk cap", "JOINT": "joint stress cap"}


def reason_text(code: str) -> str:
    """Engine reasons look like `UNKNOWN:CASH:CASH_STATE_UNKNOWN` (state:constraint:cause) or a bare code."""
    parts = code.split(":")
    token = parts[-1] if parts[0] in ("UNKNOWN", "STALE") and parts[-1] else code
    return REASON_TEXT.get(token, token)


def _binding(names) -> str:
    return ", ".join(LIMIT_TEXT.get(n, n) for n in names) or "none"


def size_brief(plan: dict) -> str:
    pers = plan["sizing"]["personal"]
    return (f"size limit {pers['q_allowed']:,} sh" if pers["status"] == "OK" else "size limit 0" if pers["status"] == "ZERO"
            else "size not assessed")


def size_lines(plan: dict) -> list[str]:
    pers, hyp = plan["sizing"]["personal"], plan["sizing"]["hypothetical"]
    cap = plan["entry_cap_vnd"]
    L = []
    if pers["status"] == "OK":
        q = pers["q_allowed"]
        L.append(f"Size limit: up to {q:,} shares (about {q * cap:,} VND at the cap); binding: {_binding(pers['binding'])}. "
                 f"Completeness: {pers['completeness'].lower()}.")
    elif pers["status"] == "ZERO":
        L.append(f"Size limit: 0 shares. Binding: {_binding(pers['binding'])}. A rule that is known to be zero decides, "
                 "even when other inputs are missing.")
    elif pers["status"] == "INVALID_PLAN":
        L.append("Size: the plan is invalid (stop not below entry).")
    else:
        why = [reason_text(r) for r in pers["reasons"] if not r.startswith("LIQ_")] or ["inputs missing"]
        L.append("Size: CANNOT BE ASSESSED, because " + "; ".join(dict.fromkeys(why)) + ".")
        L.append("   Examples only - these are NOT your size (empty account at the stated equity):")
        for h in hyp:
            e = f"{h['reference_equity_vnd'] / 1e6:,.0f}m"
            if h["status"] == "OK":
                L.append(f"     at {e:>6} VND equity: {h['shares']:,} shares (about {h['value_vnd']:,} VND), limit: {_binding(h['binding'])}")
            elif h["status"] == "ZERO":
                L.append(f"     at {e:>6} VND equity: 0 shares ({_binding(h['binding'])})")
            else:
                L.append(f"     at {e:>6} VND equity: cannot be assessed")
    flags = [reason_text(r) for r in pers.get("reasons", []) if r in ("LIQ_BASIS_NOT_MATCHED_TURNOVER", "UNSETTLED_EXCLUDED",
                                                                       "EQUITY_COMPONENT_MISMATCH", "STRESS_VOL_UNKNOWN")]
    if flags and pers["status"] == "OK":
        L.append("   Note: " + "; ".join(flags) + ".")
    return L


def render_plan(plan: dict, status: str | None = None, *, full: bool = True) -> str:
    ev = plan["evidence"]
    stop = plan["stop_vnd"]
    head = f"{plan['ticker']:<6} {plan.get('plan_key', '(preview, not saved)')}" + (f"   [{status}]" if status else "")
    L = [head,
         f"   Conditional setup for review. Not an order and not advice. Signal session {plan['signal_session']}, close {plan['signal_close_vnd']:,}.",
         f"   Entry session {plan['entry_session']}: buy only if the price is at or below {plan['entry_cap_vnd']:,} (limit cap; band "
         f"{plan['floor_vnd']:,} to {plan['ceiling_vnd']:,}). Above the band at the open: skip, do not chase. "
         "Not filled in that session: the plan expires.",
         (f"   Stop (experimental default): {stop:,}, {ev['stop_pct']:.1%} below the cap. " if stop else "   No stop. ")
         + f"Time exit: sell at the open of {plan['time_exit_session']} ({plan['time_exit_sessions']} sessions after entry)."]
    L += ["   " + x for x in size_lines(plan)]
    if full:
        L.append("   Why it was listed:")
        L += [f"     - {x}" for x in ev["why_listed"]]
        L.append("   Reasons not to act:")
        L += [f"     - {x}" for x in ev["reasons_against"]]
    return "\n".join(L)


def render_build(result) -> str:
    L = []
    if result.stale:
        L.append("!! STALE_INPUT - PREVIEW ONLY, NOTHING SAVED: " + "; ".join(result.stale_reasons) + ".")
        L.append("   These setups describe an old ranking. Do not treat them as the next session's plan.")
        L.append("")
    L.append(f"Baseline scan for signal session {result.signal_session}: {result.candidates_in_file} ranked names in the file, "
             f"{len(result.plans)} pass the rule (percentile and trend; best score first, not a pick list).")
    for n in result.notes:
        L.append(n)
    for p in result.plans:
        L += ["", render_plan(p, result.saved.get(p["ticker"]))]
    if result.plans:
        L += ["", "Assumptions behind the sizes:"] + [f"  - {x}" for x in result.plans[0]["sizing"]["assumptions"]]
    return "\n".join(L)


def render_list(rows: list[tuple[dict, str]]) -> str:
    if not rows:
        return "No buy plans saved."
    L = []
    for p, st in rows:
        size = size_brief(p).replace("size limit ", "")
        L.append(f"{p['entry_session']}  {p['ticker']:<6} {st:<15} cap {p['entry_cap_vnd']:>9,}  stop {p['stop_vnd'] or 0:>9,}  {size:<11} {p['plan_key']}")
    return "\n".join(L)
