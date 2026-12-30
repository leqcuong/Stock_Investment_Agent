"""Validated settings (handoff 12.2, ADR-005).

Environment variables (prefix AIS_, nested with __) override the YAML file. `None` means unknown and is never
replaced by a guess. Secrets are refused in the file: they belong in Windows Credential Manager.
"""
from __future__ import annotations

import datetime as dt
import re
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field
from pydantic_settings import BaseSettings, PydanticBaseSettingsSource, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[2]
SECRET_KEY = re.compile(r"(api[_-]?key|token|secret|passw(or)?d|credential)", re.I)


class ConfigError(ValueError):
    pass


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Account(_Strict):
    equity_vnd: int | None = Field(default=None, ge=0)   # None: unknown, no personalised sizing
    cash_vnd: int | None = Field(default=None, ge=0)      # settled cash you can spend today
    debt_vnd: int | None = Field(default=None, ge=0)      # 0 = declared debt-free; None = unknown (sizing cannot be assessed)
    as_of: dt.date | None = None                          # the day equity and cash were read; older than 3 days = stale


VnstockSource = Literal["dnse", "fhsc", "ssi", "tcbs"]


class Vnstock(_Strict):
    """The vnstock environment is separate from this app's (ADR-005): it is only ever run as a subprocess.
    vnstock generation 6 has no default data source: `source` is the one place it is named. The user holds that
    source's Open API key (`vnstock keys set <source>`); the key never goes in this file."""
    python: Path | None = None     # None: the standard location ~/.venv/Scripts/python.exe
    source: VnstockSource | None = None   # None: not chosen yet, so a refresh is blocked (never guessed)
    session_warn_hours: float = Field(default=2, gt=0, le=24)   # EXPERIMENTAL: warn when the source's session ends sooner

    def resolved_python(self) -> Path:
        return self.python or Path.home() / ".venv" / "Scripts" / "python.exe"


class SellRules(_Strict):
    """Holding-monitor rules. EXPERIMENTAL: no research track validated the trailing or target values
    (owner decision 2026-12-13: ship editable defaults, flagged, until the ADR-009 simulator tests them)."""
    time_exit_sessions: int = Field(default=10, ge=2)          # exit order executes at the open N sessions after entry
    trail_atr_multiple: float = Field(default=3.0, gt=0)        # trailing stop = highest close since entry - N x ATR14
    trail_activation_r: float = Field(default=1.0, ge=0)        # trailing starts once the highest close is >= entry + this x R
    target_r_multiple: float | None = Field(default=2.0, gt=0)  # target when the plan names none; None switches it off
    atr_period: int = Field(default=14, ge=2)
    stale_broker_sessions: int = Field(default=5, ge=1)         # a broker snapshot older than this is not used to cap sellable


class Sizing(_Strict):
    """Per-trade risk limits (R10 4.1, handoff 11) and the cost model. Fee and tax rates are PLACEHOLDERS until the owner
    enters the real broker tariff and confirms the sale-tax rule (R03: 0.1% is a labelled assumption, not verified law)."""
    risk_per_trade: float = Field(default=0.005, gt=0, le=0.05)       # planned loss incl. costs, share of equity
    stress_per_trade: float = Field(default=0.01, gt=0, le=0.1)       # loss under the stress shock
    heat_cap: float = Field(default=0.015, gt=0, le=0.2)              # all open stop-risk together
    joint_cap: float = Field(default=0.03, gt=0, le=0.3)              # all stress losses together
    name_cap: float = Field(default=0.10, gt=0, le=1)
    sector_cap: float | None = Field(default=0.20, gt=0, le=1)        # None switches the theme limit off
    participation: float = Field(default=0.001, gt=0, le=0.05)        # share of the 20-day median volume
    fee_buy_rate: float = Field(default=0.0015, ge=0, le=0.02)        # placeholder: broker tariff not entered
    fee_sell_rate: float = Field(default=0.0015, ge=0, le=0.02)
    tax_rate: float = Field(default=0.001, ge=0, le=0.02)             # placeholder: sale tax, unverified
    min_fee_vnd: int = Field(default=0, ge=0)
    gap_allowance: float = Field(default=0.025, ge=0, le=0.3)         # extra loss below the stop for an overnight gap
    vol_multiple: float = Field(default=3.0, gt=0, le=10)             # stress shock = max(3 limit-down days, m*sigma*sqrt(10))
    stop_atr_multiple: float = Field(default=2.0, gt=0, le=10)        # EXPERIMENTAL default stop: entry - m x ATR%
    stop_min_pct: float = Field(default=0.03, gt=0, lt=1)             # ... clipped to this range
    stop_max_pct: float = Field(default=0.12, gt=0, lt=1)
    reference_equities_vnd: list[int] = Field(default_factory=lambda: [100_000_000, 500_000_000, 2_000_000_000])
    max_candidates: int = Field(default=5, ge=1, le=20)


class Analysis(_Strict):
    """The daily snapshot and board (spec v2 6.2). EXPERIMENTAL thresholds (D4), always shown as such. What
    selects a stock (liquidity, percentile, risk rules, market gate) is not a setting: it belongs to the method version in
    analysis/features.py and analysis/factors.py, which the backtest judges; the ATR band of criterion C4 is the default-stop range of `sizing` (stop_min_pct..stop_max_pct)."""
    breadth_min: float = Field(default=0.5, gt=0, lt=1)          # share of eligible names above SMA20 for "wide" breadth
    sector_min_names: int = Field(default=5, ge=1)                # fewer eligible names: the sector median is not shown
    min_ranked: int = Field(default=30, ge=2)                     # fewer eligible names: no RS20 percentile at all
    near_stop_pct: float = Field(default=0.03, gt=0, lt=1)        # a held close within this above the stop is pointed out
    coverage_min: float = Field(default=0.8, gt=0, le=1)          # liquid names priced on the session, below: no buy plans
    near_pct_band: float = Field(default=10, ge=0, le=50)         # "near": above SMA20 and this close below the percentile


class Fundamentals(_Strict):
    """Quarterly financial statements (spec v3 S11b), fetched by `ai-scanner fundamentals` through vnstock. The source's
    Open API key is stored by `vnstock keys set <source>` in Windows Credential Manager, never here. Data is for the key
    holder's own use: it is not redistributed (docs/THIRD_PARTY.md)."""
    source: Literal["fhsc"] | None = None        # None: no statements are fetched and the "Tài chính" tab says so
    max_symbols: int = Field(default=100, ge=1, le=500)      # names fetched per run (about 75 s each; the weekly task stops at 3 h)
    refetch_days: int = Field(default=7, ge=1, le=90)        # a name fetched more recently than this is skipped
    key_warn_days: int = Field(default=5, ge=0, le=30)       # remind this many days before the source retires the key


class Ai(_Strict):
    """Paragraphs written by Claude from the statement score (spec v7 H4, analysis/narrate.py). Off by default: it sends statement figures
    to Anthropic, which the terms of the statement source may not allow (docs/THIRD_PARTY.md), and each paragraph costs money. The
    sign-in belongs to the owner (`ant auth login` or ANTHROPIC_API_KEY), never to this file."""
    enabled: bool = False
    model: str = "claude-opus-5-6"
    max_symbols: int = Field(default=20, ge=1, le=400)       # paragraphs per run; a name keeps its paragraph until its figures change


class Backup(_Strict):
    """Where verified copies of app_state.sqlite and scanner.sqlite go. Pick a folder on ANOTHER drive or a synced folder:
    a copy on the same drive does not survive losing the disk. null = data/backups (same drive, and the status says so)."""
    dir: Path | None = None
    keep: int = Field(default=14, ge=1, le=365)                  # newest complete copies kept
    max_age_hours: int = Field(default=36, ge=1)                 # older than this = STALE in the digest
    min_interval_minutes: int = Field(default=60, ge=0)          # repeated runs inside this window do not copy again


class Remote(_Strict):
    """Looking at the screens from the owner's own phone through Tailscale Serve (ADR-016). Off unless both are set. The server
    itself stays on 127.0.0.1; a request that comes through the private network is view-only and must carry this login."""
    host: str | None = None                                      # this computer's name in the private network, e.g. pc.tail1234.ts.net
    login: str | None = None                                     # the owner's Tailscale login, as `tailscale serve` reports it


class Alerts(_Strict):
    channel: Literal["inbox"] = "inbox"                    # always on; phone channels live in channel_log (alerts/dispatch.py)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="AIS_", env_nested_delimiter="__", extra="forbid")

    mode: Literal["paper"] = "paper"                       # operation mode (handoff 12.2); no order placement
    data_dir: Path = Path("data")
    account: Account = Account()
    alerts: Alerts = Alerts()
    vnstock: Vnstock = Vnstock()
    sell_rules: SellRules = SellRules()
    sizing: Sizing = Sizing()
    backup: Backup = Backup()
    analysis: Analysis = Analysis()
    fundamentals: Fundamentals = Fundamentals()
    ai: Ai = Ai()
    remote: Remote = Remote()

    @classmethod
    def settings_customise_sources(cls, settings_cls, init_settings: PydanticBaseSettingsSource,
                                   env_settings: PydanticBaseSettingsSource, *args, **kwargs):
        return env_settings, init_settings                 # environment wins over the file

    def resolved_data_dir(self, base: Path = ROOT) -> Path:
        return self.data_dir if self.data_dir.is_absolute() else base / self.data_dir

    @property
    def crawl_db(self) -> Path:        # written only by scripts/backfill/backfill.py
        return self.resolved_data_dir() / "market_daily.sqlite"

    @property
    def scanner_db(self) -> Path:      # written only by the batch run
        return self.resolved_data_dir() / "scanner.sqlite"

    @property
    def app_state_db(self) -> Path:    # written only by the UI, through one commands module
        return self.resolved_data_dir() / "app_state.sqlite"

    @property
    def fundamentals_db(self) -> Path:  # written only by scripts/fundamentals/fetch.py (vnstock environment)
        return self.resolved_data_dir() / "fundamentals.sqlite"

    @property
    def world_file(self) -> Path:      # written only by scripts/context/fetch.py (vnstock environment)
        return self.resolved_data_dir() / "world.json"

    @property
    def ai_notes(self) -> Path:        # written only by `ai-scanner ai-notes`
        return self.resolved_data_dir() / "ai_notes.json"


def _find_secret_keys(node, path="") -> list[str]:
    found = []
    if isinstance(node, dict):
        for k, v in node.items():
            here = f"{path}.{k}" if path else str(k)
            if SECRET_KEY.search(str(k)):
                found.append(here)
            found += _find_secret_keys(v, here)
    return found


def load_settings(path: Path | str | None = None) -> Settings:
    data = {}
    if path is not None:
        raw = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
        if not isinstance(raw, dict):
            raise ConfigError("the config file must be a mapping")
        bad = _find_secret_keys(raw)
        if bad:
            raise ConfigError(f"secrets must not be stored in the config file: {', '.join(bad)}")
        data = raw
    try:
        return Settings(**data)
    except ValueError as exc:   # pydantic ValidationError is a ValueError
        raise ConfigError(str(exc)) from exc
