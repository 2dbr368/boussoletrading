"""Stratégie de scalping « pullback dans la tendance ».

Long (symétrique en short) :
1. Tendance : EMA50 > EMA200, clôture > EMA200 et (option) > VWAP du jour.
2. Pullback : le prix a touché l'EMA21 au cours des N dernières bougies,
   et le RSI(7) est passé sous 40 (respiration du marché).
3. Déclencheur : le RSI recroise 50 à la hausse, bougie verte clôturant
   au-dessus de l'EMA21.
4. Filtres : volatilité (ATR en % du prix) dans une plage, session horaire.
5. Stop : sous le plus bas des 5 dernières bougies (moins un tampon),
   au minimum 0.8 ATR ; trade ignoré si le stop dépasse 2 ATR.
6. Objectifs : TP1/TP2/TP3 à 1R/2R/3R, stop au point d'entrée après TP1.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, time

import numpy as np
import pandas as pd

from .config import StrategyParams
from .indicators import atr, ema, rsi, session_vwap


@dataclass
class Signal:
    side: str               # "long" | "short"
    time: datetime          # clôture de la bougie qui déclenche
    entry: float            # prix de référence (clôture)
    stop: float
    targets: list[float]
    atr: float
    reason: str = ""
    meta: dict = field(default_factory=dict)

    @property
    def risk_per_unit(self) -> float:
        return abs(self.entry - self.stop)


def parse_sessions(sessions: list[str]) -> list[tuple[time, time]]:
    out = []
    for s in sessions:
        a, b = s.split("-")
        out.append((time.fromisoformat(a.strip()), time.fromisoformat(b.strip())))
    return out


def in_sessions(index: pd.DatetimeIndex, sessions: list[str]) -> np.ndarray:
    if not sessions:
        return np.ones(len(index), dtype=bool)
    t = index.time
    mask = np.zeros(len(index), dtype=bool)
    for start, end in parse_sessions(sessions):
        if start <= end:
            mask |= (t >= start) & (t < end)
        else:  # session à cheval sur minuit
            mask |= (t >= start) | (t < end)
    return mask


def prepare(df: pd.DataFrame, p: StrategyParams, sessions: list[str] | None = None) -> pd.DataFrame:
    """Ajoute indicateurs et colonnes de signal. df : open/high/low/close/volume, index UTC."""
    d = df.copy()
    d["ema_fast"] = ema(d["close"], p.ema_fast)
    d["ema_mid"] = ema(d["close"], p.ema_mid)
    d["ema_slow"] = ema(d["close"], p.ema_slow)
    d["rsi"] = rsi(d["close"], p.rsi_len)
    d["atr"] = atr(d, p.atr_len)
    d["vwap"] = session_vwap(d)
    d["atr_pct"] = d["atr"] / d["close"] * 100

    lb = p.pullback_lookback
    vol_ok = d["atr_pct"].between(p.min_atr_pct, p.max_atr_pct)
    sess_ok = pd.Series(in_sessions(d.index, sessions or []), index=d.index)
    rsi_prev = d["rsi"].shift()

    trend_up = (d["ema_mid"] > d["ema_slow"]) & (d["close"] > d["ema_slow"])
    trend_dn = (d["ema_mid"] < d["ema_slow"]) & (d["close"] < d["ema_slow"])
    if p.use_vwap_filter:
        trend_up &= d["close"] > d["vwap"]
        trend_dn &= d["close"] < d["vwap"]

    touched_up = (d["low"] - d["ema_fast"]).rolling(lb).min() <= 0
    touched_dn = (d["high"] - d["ema_fast"]).rolling(lb).max() >= 0
    dipped = d["rsi"].rolling(lb).min() < p.rsi_reset
    spiked = d["rsi"].rolling(lb).max() > (100 - p.rsi_reset)

    trig_up = (rsi_prev <= p.rsi_trigger) & (d["rsi"] > p.rsi_trigger) & \
              (d["close"] > d["ema_fast"]) & (d["close"] > d["open"])
    trig_dn = (rsi_prev >= 100 - p.rsi_trigger) & (d["rsi"] < 100 - p.rsi_trigger) & \
              (d["close"] < d["ema_fast"]) & (d["close"] < d["open"])

    d["long_setup"] = (trend_up & touched_up & dipped & trig_up & vol_ok & sess_ok).fillna(False)
    d["short_setup"] = (trend_dn & touched_dn & spiked & trig_dn & vol_ok & sess_ok).fillna(False)
    d["swing_low"] = d["low"].rolling(p.swing_lookback).min()
    d["swing_high"] = d["high"].rolling(p.swing_lookback).max()
    return d


def signal_at(d: pd.DataFrame, i: int, p: StrategyParams, cost_pct: float = 0.0) -> Signal | None:
    """Construit le signal de la bougie i (déjà clôturée) si les conditions sont réunies.

    cost_pct : frais + slippage aller-retour en % du prix. Le signal est ignoré si ce
    coût dépasse max_cost_r fois le risque (stop trop serré pour être rentable)."""
    if i < p.warmup:
        return None
    row = d.iloc[i]
    a = float(row["atr"])
    if not np.isfinite(a) or a <= 0:
        return None
    entry = float(row["close"])

    if row["long_setup"]:
        side = "long"
        structural = float(row["swing_low"]) - p.sl_buffer_atr * a
        dist = max(entry - structural, p.sl_atr_min * a)
        stop = entry - dist
    elif row["short_setup"]:
        side = "short"
        structural = float(row["swing_high"]) + p.sl_buffer_atr * a
        dist = max(structural - entry, p.sl_atr_min * a)
        stop = entry + dist
    else:
        return None

    if dist > p.sl_atr_max * a:
        return None
    if cost_pct > 0 and cost_pct / (dist / entry * 100) > p.max_cost_r:
        return None
    sign = 1 if side == "long" else -1
    targets = [entry + sign * r * dist for r in p.tp_r]
    direction = "haussière" if side == "long" else "baissière"
    reason = (
        f"Tendance {direction} (EMA{p.ema_mid}/{p.ema_slow}, VWAP), pullback sur EMA{p.ema_fast}, "
        f"RSI{p.rsi_len} relance ({row['rsi']:.0f}). ATR {row['atr_pct']:.3f}%."
    )
    return Signal(side, d.index[i].to_pydatetime(), entry, stop, targets, a, reason)
