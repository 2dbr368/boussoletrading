"""Suivi d'un trade multi-objectifs (TP1/TP2/TP3), utilisé par le backtest et le paper trading."""
from __future__ import annotations

import itertools
from dataclasses import dataclass, field
from datetime import datetime

_ids = itertools.count(1)


@dataclass
class Leg:
    qty: float
    target: float
    open: bool = True


@dataclass
class Fill:
    time: datetime
    price: float
    qty: float
    kind: str  # "TP1".."TPn", "SL", "BE", "TIME"


@dataclass
class Trade:
    instrument: str
    side: str
    entry_time: datetime
    entry_price: float
    stop: float
    legs: list[Leg]
    fee_pct: float = 0.0
    slippage_pct: float = 0.0
    reason: str = ""
    id: int = field(default_factory=lambda: next(_ids))
    initial_stop: float = 0.0
    bars: int = 0
    fills: list[Fill] = field(default_factory=list)
    breakeven_done: bool = False
    meta: dict = field(default_factory=dict)  # identifiants d'ordres chez le broker

    def __post_init__(self) -> None:
        if not self.initial_stop:
            self.initial_stop = self.stop

    @property
    def sign(self) -> int:
        return 1 if self.side == "long" else -1

    @property
    def qty(self) -> float:
        return sum(l.qty for l in self.legs)

    @property
    def open_qty(self) -> float:
        return sum(l.qty for l in self.legs if l.open)

    @property
    def closed(self) -> bool:
        return self.open_qty <= 1e-12

    def _close_legs(self, legs: list[Leg], t: datetime, price: float, kind: str) -> list[Fill]:
        out = []
        for leg in legs:
            if leg.open:
                leg.open = False
                f = Fill(t, price, leg.qty, kind)
                self.fills.append(f)
                out.append(f)
        return out

    def on_bar(self, t: datetime, o: float, h: float, l: float, c: float,
               max_bars: int = 0, breakeven_after_tp1: bool = True) -> list[Fill]:
        """Fait avancer le trade d'une bougie. Hypothèse prudente : si le stop et
        un objectif sont touchés dans la même bougie, le stop est pris en premier."""
        if self.closed:
            return []
        fills: list[Fill] = []
        s = self.sign
        slip = self.slippage_pct / 100

        stop_hit = (l <= self.stop) if s > 0 else (h >= self.stop)
        if stop_hit:
            # Gap au-delà du stop : exécution à l'ouverture
            base = min(o, self.stop) if s > 0 else max(o, self.stop)
            price = base * (1 - s * slip)
            kind = "BE" if self.breakeven_done else "SL"
            return self._close_legs(self.legs, t, price, kind)

        for n, leg in enumerate(self.legs, start=1):
            if not leg.open:
                continue
            reached = (h >= leg.target) if s > 0 else (l <= leg.target)
            if not reached:
                break  # les objectifs sont ordonnés
            fills += self._close_legs([leg], t, leg.target, f"TP{n}")
            if n == 1 and breakeven_after_tp1 and not self.breakeven_done:
                self.stop = self.entry_price
                self.breakeven_done = True

        self.bars += 1
        if not self.closed and max_bars and self.bars >= max_bars:
            fills += self._close_legs(self.legs, t, c * (1 - s * slip), "TIME")
        return fills

    def close_all(self, t: datetime, price: float, kind: str = "MANUAL") -> list[Fill]:
        return self._close_legs(self.legs, t, price, kind)

    # --- Résultats ---------------------------------------------------------
    @property
    def gross_pnl(self) -> float:
        return sum(self.sign * (f.price - self.entry_price) * f.qty for f in self.fills)

    @property
    def fees(self) -> float:
        fee = self.fee_pct / 100
        entry_fee = self.entry_price * self.qty * fee
        exit_fee = sum(f.price * f.qty * fee for f in self.fills)
        return entry_fee + exit_fee

    @property
    def pnl(self) -> float:
        return self.gross_pnl - self.fees

    @property
    def r_multiple(self) -> float:
        risk = abs(self.entry_price - self.initial_stop) * self.qty
        return self.pnl / risk if risk > 0 else 0.0

    @property
    def exit_time(self) -> datetime | None:
        return self.fills[-1].time if self.closed and self.fills else None

    def summary(self) -> dict:
        return {
            "id": self.id,
            "instrument": self.instrument,
            "side": self.side,
            "entry_time": self.entry_time,
            "exit_time": self.exit_time,
            "entry": round(self.entry_price, 6),
            "stop": round(self.initial_stop, 6),
            "targets": "/".join(f"{l.target:.6g}" for l in self.legs),
            "qty": self.qty,
            "exits": " ".join(f.kind for f in self.fills),
            "bars": self.bars,
            "pnl": round(self.pnl, 4),
            "fees": round(self.fees, 4),
            "r": round(self.r_multiple, 3),
            "reason": self.reason,
        }


def build_trade(instrument: str, signal, entry_time: datetime, entry_price: float, qty: float,
                split: list[float], fee_pct: float, slippage_pct: float, qty_step: float = 0.0) -> Trade:
    """Crée un trade en découpant la quantité selon tp_split (le reste va au dernier TP)."""
    from .risk import round_step

    legs, remaining = [], qty
    for i, (target, frac) in enumerate(zip(signal.targets, split)):
        q = remaining if i == len(split) - 1 else round_step(qty * frac, qty_step)
        q = min(q, remaining)
        remaining -= q
        if q > 0:
            legs.append(Leg(q, target))
    # Le stop et les objectifs gardent la même distance en prix que le signal,
    # recalés sur le prix d'exécution réel.
    shift = entry_price - signal.entry
    for leg in legs:
        leg.target += shift
    return Trade(instrument, signal.side, entry_time, entry_price, signal.stop + shift, legs,
                 fee_pct=fee_pct, slippage_pct=slippage_pct, reason=signal.reason)
