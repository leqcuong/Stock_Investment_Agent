"""Validated settings (handoff 12.2, ADR-005).

Environment variables (prefix AIS_, nested with __) override the YAML file. `None` means unknown and is never
replaced by a guess. Secrets are refused in the file: they belong in Windows Credential Manager.
"""
from __future__ import annotations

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
    cash_vnd: int | None = Field(default=None, ge=0)


class Vnstock(_Strict):
    """The vnstock environment is separate from this app's (ADR-005): it is only ever run as a subprocess."""
    python: Path | None = None     # None: the standard location ~/.venv/Scripts/python.exe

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


class Alerts(_Strict):
    channel: Literal["inbox"] = "inbox"                    # no external channel until the owner picks one


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="AIS_", env_nested_delimiter="__", extra="forbid")

    mode: Literal["paper"] = "paper"                       # operation mode (handoff 12.2); no order placement
    data_dir: Path = Path("data")
    account: Account = Account()
    alerts: Alerts = Alerts()
    vnstock: Vnstock = Vnstock()
    sell_rules: SellRules = SellRules()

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
