"""Gestion du risque : taille de position et garde-fous du compte."""
from __future__ import annotations

import math
from collections import defaultdict
from datetime import date, datetime

from .config import RiskParams
from .strategy import Signal


def round_step(qty: float, step: float) -> float:
    if step <= 0:
        return qty
    return math.floor(qty / step + 1e-9) * step


class RiskManager:
    """Partagé entre tous les instruments : la perte journalière est globale,
    le nombre de trades, les pertes consécutives et le cooldown sont par instrument."""

    def __init__(self, params: RiskParams, equity: float):
        self.p = params
        self.day: date | None = None
        self.day_start_equity = equity
        self.day_pnl = 0.0
        self.trades_today: dict[str, int] = defaultdict(int)
        self.consec_losses: dict[str, int] = defaultdict(int)
        self.cooldown_until_bar: dict[str, int] = defaultdict(lambda: -1)

    def _roll_day(self, t: datetime, equity: float) -> None:
        d = t.date()
        if d != self.day:
            self.day = d
            self.day_start_equity = equity
            self.day_pnl = 0.0
            self.trades_today.clear()
            self.consec_losses.clear()

    def can_trade(self, name: str, t: datetime, bar_index: int, equity: float) -> tuple[bool, str]:
        self._roll_day(t, equity)
        if self.day_pnl <= -self.p.max_daily_loss_pct / 100 * self.day_start_equity:
            return False, "perte journalière max atteinte"
        if self.trades_today[name] >= self.p.max_trades_per_day:
            return False, "nombre max de trades du jour"
        if self.consec_losses[name] >= self.p.max_consecutive_losses:
            return False, "pertes consécutives max"
        if bar_index <= self.cooldown_until_bar[name]:
            return False, "cooldown après perte"
        return True, ""

    def size(self, equity: float, signal: Signal, qty_step: float = 0.0, min_qty: float = 0.0) -> float:
        """Quantité (en unités de l'actif : BTC, once d'or) pour risquer risk_per_trade_pct."""
        risk_cash = equity * self.p.risk_per_trade_pct / 100
        if signal.risk_per_unit <= 0:
            return 0.0
        qty = risk_cash / signal.risk_per_unit
        max_qty = equity * self.p.max_leverage / signal.entry
        qty = round_step(min(qty, max_qty), qty_step)
        return qty if qty >= max(min_qty, 1e-12) else 0.0

    def on_open(self, name: str, t: datetime, equity: float) -> None:
        self._roll_day(t, equity)
        self.trades_today[name] += 1

    def on_close(self, name: str, pnl: float, bar_index: int) -> None:
        self.day_pnl += pnl
        if pnl < 0:
            self.consec_losses[name] += 1
            self.cooldown_until_bar[name] = bar_index + self.p.cooldown_bars_after_loss
        else:
            self.consec_losses[name] = 0
