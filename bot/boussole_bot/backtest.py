"""Backtest bougie par bougie, avec les mêmes règles que le bot en direct.

- Le signal est évalué à la clôture de la bougie i, l'entrée se fait à l'ouverture
  de la bougie i+1 (plus le slippage).
- Frais appliqués à l'entrée et à chaque sortie.
- Stop et objectif dans la même bougie : stop pris en premier (hypothèse prudente).
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from .config import Instrument, RiskParams
from .position import Trade, build_trade
from .risk import RiskManager
from .strategy import prepare, signal_at


@dataclass
class BacktestResult:
    trades: list[Trade]
    equity: pd.Series
    stats: dict

    def trades_df(self) -> pd.DataFrame:
        return pd.DataFrame([t.summary() for t in self.trades])


def compute_stats(trades: list[Trade], equity: pd.Series, start_equity: float) -> dict:
    pnls = np.array([t.pnl for t in trades])
    rs = np.array([t.r_multiple for t in trades])
    wins, losses = pnls[pnls > 0], pnls[pnls <= 0]
    peak = equity.cummax()
    dd = ((equity - peak) / peak).min() if len(equity) else 0.0
    raw = {
        "trades": len(trades),
        "win_rate_pct": round(100 * len(wins) / len(pnls), 1) if len(pnls) else 0.0,
        "profit_factor": round(wins.sum() / -losses.sum(), 2) if losses.sum() < 0 else float("inf") if len(wins) else 0.0,
        "expectancy_r": round(rs.mean(), 3) if len(rs) else 0.0,
        "avg_win": round(wins.mean(), 2) if len(wins) else 0.0,
        "avg_loss": round(losses.mean(), 2) if len(losses) else 0.0,
        "net_pnl": round(pnls.sum(), 2),
        "fees": round(sum(t.fees for t in trades), 2),
        "return_pct": round(100 * pnls.sum() / start_equity, 2),
        "max_drawdown_pct": round(100 * dd, 2),
        "longs": sum(t.side == "long" for t in trades),
        "shorts": sum(t.side == "short" for t in trades),
        "tp1_hit_pct": round(100 * np.mean([any(f.kind == "TP1" for f in t.fills) for t in trades]), 1) if trades else 0.0,
    }
    return {k: (int(v) if k in ("trades", "longs", "shorts") else float(v)) for k, v in raw.items()}


def run_backtest(df: pd.DataFrame, inst: Instrument, risk: RiskParams,
                 start_equity: float = 10_000.0, qty_step: float = 0.0) -> BacktestResult:
    p = inst.strategy
    d = prepare(df, p, inst.sessions)
    rm = RiskManager(risk, start_equity)
    equity = start_equity
    trades: list[Trade] = []
    open_trade: Trade | None = None
    pending = None
    curve = np.full(len(d), np.nan)

    o, h, l, c = (d[k].to_numpy() for k in ("open", "high", "low", "close"))
    idx = d.index

    for i in range(len(d)):
        t = idx[i].to_pydatetime()

        # 1) Entrée sur l'ouverture de cette bougie si un signal attend
        if pending is not None and open_trade is None:
            sig = pending
            pending = None
            slip = inst.slippage_pct / 100
            fill = o[i] * (1 + slip) if sig.side == "long" else o[i] * (1 - slip)
            # Ouverture déjà au-delà du stop : on annule
            if (sig.side == "long" and fill > sig.stop) or (sig.side == "short" and fill < sig.stop):
                qty = rm.size(equity, sig, qty_step)
                if qty > 0:
                    open_trade = build_trade(inst.name, sig, t, fill, qty, p.tp_split,
                                             inst.fee_pct, inst.slippage_pct, qty_step)
                    rm.on_open(inst.name, t, equity)

        # 2) Gestion du trade ouvert sur cette bougie
        if open_trade is not None:
            open_trade.on_bar(t, o[i], h[i], l[i], c[i], p.max_bars_in_trade, p.breakeven_after_tp1)
            if open_trade.closed:
                equity += open_trade.pnl
                rm.on_close(inst.name, open_trade.pnl, i)
                trades.append(open_trade)
                open_trade = None

        # 3) Nouveau signal à la clôture
        if open_trade is None and pending is None:
            ok, _ = rm.can_trade(inst.name, t, i, equity)
            if ok:
                pending = signal_at(d, i, p, inst.round_trip_cost_pct)

        mark = equity
        if open_trade is not None:
            mark += open_trade.sign * (c[i] - open_trade.entry_price) * open_trade.open_qty + \
                    sum(open_trade.sign * (f.price - open_trade.entry_price) * f.qty for f in open_trade.fills)
        curve[i] = mark

    if open_trade is not None:  # clôture forcée en fin de données
        open_trade.close_all(idx[-1].to_pydatetime(), c[-1], "END")
        equity += open_trade.pnl
        trades.append(open_trade)
        curve[-1] = equity

    eq = pd.Series(curve, index=idx)
    return BacktestResult(trades, eq, compute_stats(trades, eq, start_equity))
