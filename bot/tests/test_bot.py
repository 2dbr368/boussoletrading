from datetime import datetime, timezone

import numpy as np
import pandas as pd
import pytest

from boussole_bot.backtest import run_backtest
from boussole_bot.config import Instrument, RiskParams, StrategyParams, load_config
from boussole_bot.data import load_csv, resample, save_csv, synthetic_ohlcv
from boussole_bot.indicators import atr, ema, rsi
from boussole_bot.notifier import signal_message
from boussole_bot.position import Leg, Trade, build_trade
from boussole_bot.risk import RiskManager
from boussole_bot.strategy import Signal, in_sessions, prepare, signal_at

T0 = datetime(2026, 1, 5, 10, tzinfo=timezone.utc)


def long_trade(**kw):
    legs = [Leg(0.5, 101), Leg(0.3, 102), Leg(0.2, 103)]
    return Trade("BTC", "long", T0, 100.0, 99.0, legs, **kw)


def test_indicators_basic():
    s = pd.Series(np.arange(1, 101, dtype=float))
    assert ema(s, 10).iloc[-1] == pytest.approx(95.5, abs=0.1)
    assert rsi(s, 7).iloc[-1] == 100  # que des hausses
    df = pd.DataFrame({"high": s + 1, "low": s - 1, "close": s})
    assert atr(df, 14).iloc[-1] == pytest.approx(2.0, abs=1e-6)


def test_stop_first_when_bar_hits_both():
    t = long_trade()
    t.on_bar(T0, 100, 101.5, 98.5, 100)
    assert t.closed and t.fills[0].kind == "SL"
    assert t.r_multiple == pytest.approx(-1.0)


def test_tp1_then_breakeven():
    t = long_trade()
    t.on_bar(T0, 100, 101.2, 99.5, 101)
    assert [f.kind for f in t.fills] == ["TP1"] and t.stop == 100.0
    t.on_bar(T0, 101, 101.1, 99.9, 100)
    assert t.closed and t.fills[-1].kind == "BE"
    assert t.r_multiple == pytest.approx(0.5)  # 0.5 de la position à +1R


def test_all_targets():
    t = long_trade()
    t.on_bar(T0, 100, 103.5, 99.5, 103)
    assert t.closed and [f.kind for f in t.fills] == ["TP1", "TP2", "TP3"]
    assert t.r_multiple == pytest.approx(0.5 * 1 + 0.3 * 2 + 0.2 * 3)


def test_short_and_gap_through_stop():
    t = Trade("GOLD", "short", T0, 100.0, 101.0, [Leg(1, 99)])
    t.on_bar(T0, 102, 102.5, 101.5, 102)  # ouverture au-dessus du stop
    assert t.fills[0].price == 102 and t.r_multiple == pytest.approx(-2.0)


def test_time_exit_and_fees():
    t = long_trade(fee_pct=0.1)
    for _ in range(3):
        t.on_bar(T0, 100, 100.5, 99.8, 100.2, max_bars=3)
    assert t.closed and t.fills[-1].kind == "TIME"
    assert t.fees == pytest.approx(100 * 1 * 0.001 + 100.2 * 1 * 0.001)


def test_position_sizing_and_leverage_cap():
    rm = RiskManager(RiskParams(risk_per_trade_pct=1.0, max_leverage=5), 10_000)
    sig = Signal("long", T0, 100.0, 99.0, [101, 102, 103], 0.5)
    assert rm.size(10_000, sig) == pytest.approx(100.0)  # 100 $ de risque / 1 $
    tight = Signal("long", T0, 100.0, 99.99, [100.01], 0.01)
    assert rm.size(10_000, tight) == pytest.approx(500.0)  # plafonné à 5x
    assert rm.size(10_000, sig, qty_step=30) == 90


def test_risk_guards():
    rm = RiskManager(RiskParams(max_daily_loss_pct=2, max_consecutive_losses=2, cooldown_bars_after_loss=3), 10_000)
    assert rm.can_trade("BTC", T0, 0, 10_000)[0]
    rm.on_close("BTC", -50, 10)
    assert not rm.can_trade("BTC", T0, 12, 10_000)[0]  # cooldown
    assert rm.can_trade("BTC", T0, 14, 10_000)[0]
    rm.on_close("BTC", -50, 14)
    assert rm.can_trade("BTC", T0, 30, 10_000)[1] == "pertes consécutives max"
    rm.on_close("GOLD", -150, 30)
    assert rm.can_trade("GOLD", T0, 40, 10_000)[1] == "perte journalière max atteinte"
    nxt = datetime(2026, 1, 6, 10, tzinfo=timezone.utc)
    assert rm.can_trade("BTC", nxt, 50, 9_750)[0]  # remise à zéro le lendemain


def test_build_trade_split_and_shift():
    sig = Signal("long", T0, 100.0, 99.0, [101.0, 102.0, 103.0], 0.5)
    t = build_trade("BTC", sig, T0, 100.5, 1.0, [0.5, 0.3, 0.2], 0.05, 0.0, qty_step=0.1)
    assert [l.qty for l in t.legs] == pytest.approx([0.5, 0.3, 0.2])
    assert t.stop == 99.5 and t.legs[0].target == 101.5


def test_sessions():
    idx = pd.date_range("2026-01-05 06:00", periods=6, freq="1h", tz="UTC")
    assert in_sessions(idx, ["07:00-09:00"]).tolist() == [False, True, True, False, False, False]
    assert in_sessions(idx, ["22:00-07:00"]).tolist() == [True, False, False, False, False, False]


def test_signals_are_consistent():
    p = StrategyParams()
    d = prepare(synthetic_ohlcv(6000, seed=3), p)
    found = 0
    for i in np.flatnonzero(d["long_setup"] | d["short_setup"]):
        s = signal_at(d, i, p)
        if s is None:
            continue
        found += 1
        if s.side == "long":
            assert s.stop < s.entry < s.targets[0] < s.targets[-1]
        else:
            assert s.stop > s.entry > s.targets[0] > s.targets[-1]
        assert s.risk_per_unit >= p.sl_atr_min * s.atr - 1e-9
    assert found > 0


def test_cost_filter_blocks_tight_stops():
    p = StrategyParams(max_cost_r=0.2)
    d = prepare(synthetic_ohlcv(6000, seed=3), p)
    idx = np.flatnonzero(d["long_setup"] | d["short_setup"])
    assert any(signal_at(d, i, p) for i in idx)
    assert not any(signal_at(d, i, p, cost_pct=5.0) for i in idx)


def test_backtest_runs_and_accounts():
    inst = Instrument("BTC", "BTC/USDT:USDT", fee_pct=0.02, strategy=StrategyParams(max_cost_r=1.0))
    res = run_backtest(synthetic_ohlcv(8000, seed=1), inst, RiskParams(), 10_000)
    assert res.stats["trades"] > 0
    assert res.equity.iloc[-1] == pytest.approx(10_000 + sum(t.pnl for t in res.trades))
    # Pas de chevauchement : une position à la fois
    for a, b in zip(res.trades, res.trades[1:]):
        assert b.entry_time > a.exit_time


def test_csv_roundtrip_and_resample(tmp_path):
    df = synthetic_ohlcv(100)
    save_csv(df, tmp_path / "x.csv")
    back = load_csv(tmp_path / "x.csv")
    assert back.index[0] == df.index[0] and len(back) == 100
    r = resample(df, "5m")
    assert len(r) == 20 and r["high"].iloc[0] == df["high"].iloc[:5].max()


def test_config_example_loads():
    cfg = load_config("config.example.yaml")
    names = [i.name for i in cfg.instruments]
    assert names == ["BTC", "GOLD"] and cfg.mode == "paper"
    gold = cfg.instruments[1]
    assert gold.strategy.min_atr_pct == 0.01 and gold.strategy.ema_slow == 200


def test_signal_message_format():
    msg = signal_message(long_trade(), "signals")
    for k in ("ACHAT", "Entrée", "Stop loss", "TP1", "TP3", "Raison"):
        assert k in msg
