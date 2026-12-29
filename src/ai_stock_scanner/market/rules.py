"""Price rules in raw VND (R03 4.9, broker-documented; see ADR-006). The one copy the app uses; the research
script scripts/scan/rs20_scan.py runs in the vnstock environment and has its own (tests/test_rs20_scan.py compares them)."""
from __future__ import annotations

import math

BAND = {"HOSE": 0.07, "HNX": 0.10, "UPCOM": 0.15}
UNRESOLVED_BAND = 0.07           # ADR-009: an unresolved venue uses the HOSE band


def tick_size(exchange: str | None, price: float) -> int:
    if exchange == "HOSE" or exchange is None:
        return 10 if price < 10_000 else 50 if price < 50_000 else 100
    return 100


def floor_to_tick(price: float, tick: int) -> int:
    return int(math.floor(price / tick + 1e-9) * tick)


def ceil_to_tick(price: float, tick: int) -> int:
    return int(math.ceil(price / tick - 1e-9) * tick)


def price_limits(exchange: str | None, ref_close_vnd: float) -> tuple[int, int]:
    """(floor, ceiling) for the next session from the reference close."""
    band = BAND.get(exchange, UNRESOLVED_BAND) if exchange else UNRESOLVED_BAND
    up, down = ref_close_vnd * (1 + band), ref_close_vnd * (1 - band)
    return ceil_to_tick(down, tick_size(exchange, down)), floor_to_tick(up, tick_size(exchange, up))


def closed_at_floor(exchange: str | None, close_vnd: float, prev_close_vnd: float) -> bool:
    """One-sided lock test with a one-tick tolerance (ADR-009). A floor close is not proof the whole day was untradeable."""
    floor, _ = price_limits(exchange, prev_close_vnd)
    return close_vnd <= floor + tick_size(exchange, floor)


def closed_at_ceiling(exchange: str | None, close_vnd: float, prev_close_vnd: float) -> bool:
    _, ceiling = price_limits(exchange, prev_close_vnd)
    return close_vnd >= ceiling - tick_size(exchange, ceiling)
