"""Indicateurs techniques (vectorisés, sans dépendance externe)."""
from __future__ import annotations

import numpy as np
import pandas as pd


def ema(s: pd.Series, length: int) -> pd.Series:
    return s.ewm(span=length, adjust=False, min_periods=length).mean()


def rsi(close: pd.Series, length: int) -> pd.Series:
    delta = close.diff()
    gain = delta.clip(lower=0).ewm(alpha=1 / length, adjust=False, min_periods=length).mean()
    loss = (-delta.clip(upper=0)).ewm(alpha=1 / length, adjust=False, min_periods=length).mean()
    rs = gain / loss.replace(0, np.nan)
    out = 100 - 100 / (1 + rs)
    # Pas de perte sur la période : RSI = 100
    return out.where(loss != 0, 100.0).where(gain.notna())


def atr(df: pd.DataFrame, length: int) -> pd.Series:
    prev_close = df["close"].shift()
    tr = pd.concat(
        [df["high"] - df["low"], (df["high"] - prev_close).abs(), (df["low"] - prev_close).abs()],
        axis=1,
    ).max(axis=1)
    return tr.ewm(alpha=1 / length, adjust=False, min_periods=length).mean()


def session_vwap(df: pd.DataFrame) -> pd.Series:
    """VWAP remis à zéro chaque jour (UTC). Index = DatetimeIndex UTC."""
    typical = (df["high"] + df["low"] + df["close"]) / 3
    vol = df["volume"].where(df["volume"] > 0, 1e-12)
    day = df.index.floor("D")
    pv = (typical * vol).groupby(day).cumsum()
    v = vol.groupby(day).cumsum()
    return pv / v
