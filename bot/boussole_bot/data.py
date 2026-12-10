"""Données de marché : téléchargement via ccxt, CSV, et données synthétiques pour les tests."""
from __future__ import annotations

import os
import time
from pathlib import Path

import numpy as np
import pandas as pd

COLS = ["open", "high", "low", "close", "volume"]


def make_exchange(exchange_id: str, api_key: str = "", secret: str = "", password: str = "",
                  testnet: bool = False):
    import ccxt

    ex = getattr(ccxt, exchange_id)({
        "apiKey": api_key or None,
        "secret": secret or None,
        "password": password or None,
        "enableRateLimit": True,
        "options": {"defaultType": "swap"},
    })
    ca = os.environ.get("CCXT_CA_BUNDLE")  # utile derrière un proxy d'entreprise
    if ca:
        ex.validateServerSsl = ca
    if testnet:
        ex.set_sandbox_mode(True)
    return ex


def ohlcv_to_df(rows: list[list]) -> pd.DataFrame:
    df = pd.DataFrame(rows, columns=["ts", *COLS])
    df["ts"] = pd.to_datetime(df["ts"], unit="ms", utc=True)
    df = df.drop_duplicates("ts").set_index("ts").sort_index()
    return df.astype(float)


def fetch_history(exchange, symbol: str, timeframe: str, days: float) -> pd.DataFrame:
    """Télécharge `days` jours de bougies, en paginant."""
    tf_ms = exchange.parse_timeframe(timeframe) * 1000
    since = exchange.milliseconds() - int(days * 86_400_000)
    rows: list[list] = []
    while True:
        batch = exchange.fetch_ohlcv(symbol, timeframe, since=since, limit=100)
        if not batch:
            break
        rows += batch
        since = batch[-1][0] + tf_ms
        if since >= exchange.milliseconds() - tf_ms:
            break
        time.sleep(exchange.rateLimit / 1000)
    df = ohlcv_to_df(rows)
    return drop_unclosed(df, timeframe)


def drop_unclosed(df: pd.DataFrame, timeframe: str) -> pd.DataFrame:
    """Retire la dernière bougie si elle n'est pas encore clôturée."""
    if df.empty:
        return df
    tf = pd.Timedelta(timeframe.replace("m", "min")) if timeframe.endswith("m") else pd.Timedelta(timeframe)
    now = pd.Timestamp.now(tz="UTC")
    return df[df.index + tf <= now]


def load_csv(path: str | Path) -> pd.DataFrame:
    """CSV avec une colonne de date (time/timestamp/date/ts) et open/high/low/close[/volume].
    Les timestamps numériques sont interprétés en secondes ou millisecondes."""
    df = pd.read_csv(path)
    df.columns = [c.strip().lower().strip("<>") for c in df.columns]
    tcol = next((c for c in ("ts", "timestamp", "time", "date", "datetime") if c in df.columns), None)
    if tcol is None:
        raise ValueError("Colonne de date introuvable")
    t = df[tcol]
    if np.issubdtype(t.dtype, np.number):
        unit = "ms" if t.iloc[0] > 1e11 else "s"
        idx = pd.to_datetime(t, unit=unit, utc=True)
    else:
        idx = pd.to_datetime(t, utc=True)
    if "volume" not in df.columns:
        df["volume"] = df["tick_volume"] if "tick_volume" in df.columns else 1.0
    out = df[COLS].astype(float)
    out.index = idx
    out.index.name = "ts"
    return out.sort_index()


def save_csv(df: pd.DataFrame, path: str | Path) -> None:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    out = df.copy()
    epoch = pd.Timestamp("1970-01-01", tz="UTC")
    out.insert(0, "ts", (out.index - epoch) // pd.Timedelta(milliseconds=1))
    out.to_csv(path, index=False)


def synthetic_ohlcv(n: int = 5000, start: float = 60_000.0, vol_pct: float = 0.06,
                    seed: int = 0, freq: str = "1min") -> pd.DataFrame:
    """Marche aléatoire avec régimes de tendance : pour tester la mécanique, pas la rentabilité."""
    rng = np.random.default_rng(seed)
    regime = np.repeat(rng.choice([-1, 0, 1], size=n // 300 + 1), 300)[:n]
    drift = regime * vol_pct / 100 * 0.15
    rets = drift + rng.normal(0, vol_pct / 100, n)
    close = start * np.exp(np.cumsum(rets))
    open_ = np.r_[start, close[:-1]]
    wick = np.abs(rng.normal(0, vol_pct / 100 * 0.6, n)) * close
    high = np.maximum(open_, close) + wick
    low = np.minimum(open_, close) - np.abs(rng.normal(0, vol_pct / 100 * 0.6, n)) * close
    idx = pd.date_range("2026-01-05", periods=n, freq=freq, tz="UTC")
    return pd.DataFrame({"open": open_, "high": high, "low": low, "close": close,
                         "volume": rng.uniform(1, 10, n)}, index=idx)


def resample(df: pd.DataFrame, timeframe: str) -> pd.DataFrame:
    """Agrège des bougies 1m en 3m/5m/15m..."""
    rule = timeframe.replace("m", "min") if timeframe.endswith("m") else timeframe
    out = df.resample(rule, label="left", closed="left").agg(
        {"open": "first", "high": "max", "low": "min", "close": "last", "volume": "sum"})
    return out.dropna()
