"""Interface commune des brokers."""
from __future__ import annotations

from abc import ABC, abstractmethod

import pandas as pd

from ..config import Instrument
from ..position import Fill, Trade
from ..strategy import Signal


class Broker(ABC):
    """Fournit les données et (en live) exécute les ordres."""

    @abstractmethod
    def candles(self, inst: Instrument, limit: int) -> pd.DataFrame:
        """Bougies clôturées uniquement, index UTC."""

    @abstractmethod
    def last_price(self, inst: Instrument) -> float: ...

    def spread_pct(self, inst: Instrument) -> float | None:
        return None

    def qty_limits(self, inst: Instrument) -> tuple[float, float]:
        """(pas de quantité, quantité minimale) en unités de l'actif."""
        return 0.0, 0.0

    # --- Exécution réelle (live) -----------------------------------------
    def equity(self) -> float:
        raise NotImplementedError

    def open_trade(self, inst: Instrument, signal: Signal, qty: float) -> Trade:
        raise NotImplementedError

    def sync_trade(self, inst: Instrument, trade: Trade, bar: pd.Series) -> list[Fill]:
        """Met à jour l'état du trade depuis le broker (TP touchés, stop, sortie au temps)."""
        raise NotImplementedError
