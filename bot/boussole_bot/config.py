"""Chargement de la configuration YAML en dataclasses."""
from __future__ import annotations

import copy
from dataclasses import dataclass, field, fields
from pathlib import Path

import yaml


@dataclass
class StrategyParams:
    ema_fast: int = 21
    ema_mid: int = 50
    ema_slow: int = 200
    rsi_len: int = 7
    rsi_reset: float = 40.0
    rsi_trigger: float = 50.0
    pullback_lookback: int = 6
    atr_len: int = 14
    swing_lookback: int = 5
    sl_atr_min: float = 0.8
    sl_atr_max: float = 2.0
    sl_buffer_atr: float = 0.1
    min_atr_pct: float = 0.03
    max_atr_pct: float = 0.60
    tp_r: list[float] = field(default_factory=lambda: [1.0, 2.0, 3.0])
    tp_split: list[float] = field(default_factory=lambda: [0.5, 0.3, 0.2])
    breakeven_after_tp1: bool = True
    max_bars_in_trade: int = 45
    use_vwap_filter: bool = True
    max_cost_r: float = 0.2      # frais+slippage aller-retour max, en fraction du risque

    def __post_init__(self) -> None:
        if len(self.tp_r) != len(self.tp_split):
            raise ValueError("tp_r et tp_split doivent avoir la même longueur")
        if abs(sum(self.tp_split) - 1.0) > 1e-6:
            raise ValueError("tp_split doit totaliser 1.0")
        if any(b <= a for a, b in zip(self.tp_r, self.tp_r[1:])):
            raise ValueError("tp_r doit être strictement croissant")

    @property
    def warmup(self) -> int:
        return max(self.ema_slow, self.atr_len, self.rsi_len) + 5


@dataclass
class RiskParams:
    risk_per_trade_pct: float = 0.5
    max_daily_loss_pct: float = 2.0
    max_consecutive_losses: int = 3
    max_trades_per_day: int = 12
    cooldown_bars_after_loss: int = 5
    max_leverage: float = 5.0


@dataclass
class Instrument:
    name: str
    symbol: str
    broker: str = "ccxt"
    exchange: str = "okx"
    timeframe: str = "1m"
    sessions: list[str] = field(default_factory=list)
    fee_pct: float = 0.05
    slippage_pct: float = 0.01
    max_spread_pct: float = 0.03
    server_utc_offset_hours: float = 0.0
    strategy: StrategyParams = field(default_factory=StrategyParams)

    @property
    def round_trip_cost_pct(self) -> float:
        return 2 * (self.fee_pct + self.slippage_pct)


@dataclass
class Config:
    mode: str = "paper"
    testnet: bool = True
    starting_equity: float = 10_000.0
    risk: RiskParams = field(default_factory=RiskParams)
    instruments: list[Instrument] = field(default_factory=list)
    telegram: bool = False
    journal_dir: str = "journal"
    poll_seconds: float = 5.0


def _only_known(cls, data: dict) -> dict:
    known = {f.name for f in fields(cls)}
    unknown = set(data) - known
    if unknown:
        raise ValueError(f"Clés inconnues pour {cls.__name__}: {sorted(unknown)}")
    return data


def load_config(path: str | Path) -> Config:
    raw = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    mode = raw.get("mode", "paper")
    if mode not in ("paper", "signals", "live"):
        raise ValueError(f"mode invalide: {mode}")

    base_strategy = raw.get("strategy", {}) or {}
    instruments = []
    for item in raw.get("instruments", []) or []:
        item = copy.deepcopy(item)
        merged = {**base_strategy, **(item.pop("strategy", None) or {})}
        params = StrategyParams(**_only_known(StrategyParams, merged))
        instruments.append(Instrument(**_only_known(Instrument, item), strategy=params))
    if not instruments:
        raise ValueError("Aucun instrument configuré")

    notif = raw.get("notifications", {}) or {}
    return Config(
        mode=mode,
        testnet=bool(raw.get("testnet", True)),
        starting_equity=float((raw.get("account") or {}).get("starting_equity", 10_000)),
        risk=RiskParams(**_only_known(RiskParams, raw.get("risk", {}) or {})),
        instruments=instruments,
        telegram=bool(notif.get("telegram", False)),
        journal_dir=notif.get("journal_dir", "journal"),
        poll_seconds=float(raw.get("poll_seconds", 5)),
    )
