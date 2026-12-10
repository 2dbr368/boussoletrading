"""Broker crypto via ccxt (OKX par défaut : BTC/USDT et XAU/USDT perpétuels).

En live, à l'ouverture d'un trade :
- ordre au marché pour l'entrée,
- stop au marché côté exchange (reduce-only) sur toute la position,
- un ordre limite reduce-only par objectif (TP1/TP2/TP3).
Après TP1, le stop est déplacé au prix d'entrée. Sortie au temps : clôture au marché.

ATTENTION : à valider d'abord en testnet (testnet: true dans la config).
"""
from __future__ import annotations

import logging
import os

import pandas as pd

from ..config import Instrument
from ..data import drop_unclosed, make_exchange, ohlcv_to_df
from ..position import Fill, Trade, build_trade
from ..risk import round_step
from ..strategy import Signal
from .base import Broker

log = logging.getLogger(__name__)


class CcxtBroker(Broker):
    def __init__(self, exchange_id: str = "okx", testnet: bool = True, authenticated: bool = False):
        prefix = exchange_id.upper()
        creds = {}
        if authenticated:
            creds = dict(api_key=os.environ.get(f"{prefix}_API_KEY", ""),
                         secret=os.environ.get(f"{prefix}_API_SECRET", ""),
                         password=os.environ.get(f"{prefix}_API_PASSWORD", ""))
            if not creds["api_key"]:
                raise RuntimeError(f"{prefix}_API_KEY manquant dans l'environnement (.env)")
        self.ex = make_exchange(exchange_id, testnet=testnet and authenticated, **creds)
        self.ex.load_markets()

    def _market(self, inst: Instrument) -> dict:
        return self.ex.market(inst.symbol)

    def _contract_size(self, inst: Instrument) -> float:
        m = self._market(inst)
        return float(m.get("contractSize") or 1.0) if m.get("contract") else 1.0

    # --- Données ----------------------------------------------------------
    def candles(self, inst: Instrument, limit: int) -> pd.DataFrame:
        rows: list[list] = []
        tf_ms = self.ex.parse_timeframe(inst.timeframe) * 1000
        since = self.ex.milliseconds() - (limit + 2) * tf_ms
        while len(rows) < limit + 1:
            batch = self.ex.fetch_ohlcv(inst.symbol, inst.timeframe, since=since, limit=100)
            if not batch:
                break
            rows += batch
            since = batch[-1][0] + tf_ms
            if since > self.ex.milliseconds():
                break
        return drop_unclosed(ohlcv_to_df(rows), inst.timeframe).tail(limit)

    def last_price(self, inst: Instrument) -> float:
        return float(self.ex.fetch_ticker(inst.symbol)["last"])

    def spread_pct(self, inst: Instrument) -> float | None:
        ob = self.ex.fetch_order_book(inst.symbol, limit=5)
        if not ob["bids"] or not ob["asks"]:
            return None
        bid, ask = ob["bids"][0][0], ob["asks"][0][0]
        return (ask - bid) / ((ask + bid) / 2) * 100

    def qty_limits(self, inst: Instrument) -> tuple[float, float]:
        m = self._market(inst)
        cs = self._contract_size(inst)
        step = float(m["precision"].get("amount") or 0) * cs
        mn = float((m["limits"]["amount"] or {}).get("min") or 0) * cs
        return step, mn

    # --- Exécution --------------------------------------------------------
    def equity(self) -> float:
        bal = self.ex.fetch_balance()
        return float(bal.get("total", {}).get("USDT", 0.0))

    def _contracts(self, inst: Instrument, qty: float) -> float:
        return float(self.ex.amount_to_precision(inst.symbol, qty / self._contract_size(inst)))

    def _place_stop(self, inst: Instrument, side: str, contracts: float, price: float) -> str:
        close_side = "sell" if side == "long" else "buy"
        o = self.ex.create_order(inst.symbol, "market", close_side, contracts, None,
                                 {"stopLossPrice": self.ex.price_to_precision(inst.symbol, price),
                                  "reduceOnly": True})
        return o["id"]

    def _cancel(self, inst: Instrument, order_id: str, trigger: bool = False) -> None:
        try:
            self.ex.cancel_order(order_id, inst.symbol, {"trigger": True} if trigger else {})
        except Exception as e:  # déjà exécuté ou annulé
            log.info("annulation %s ignorée: %s", order_id, e)

    def open_trade(self, inst: Instrument, signal: Signal, qty: float) -> Trade:
        side = "buy" if signal.side == "long" else "sell"
        close_side = "sell" if signal.side == "long" else "buy"
        contracts = self._contracts(inst, qty)
        order = self.ex.create_order(inst.symbol, "market", side, contracts)
        fill = float(order.get("average") or order.get("price") or self.last_price(inst))

        cs = self._contract_size(inst)
        step, _ = self.qty_limits(inst)
        trade = build_trade(inst.name, signal, pd.Timestamp.now(tz="UTC").to_pydatetime(), fill,
                            contracts * cs, inst.strategy.tp_split, inst.fee_pct, 0.0, step)
        trade.meta["contracts"] = contracts
        trade.meta["entry_order"] = order["id"]
        trade.meta["sl_order"] = self._place_stop(inst, signal.side, contracts, trade.stop)
        trade.meta["tp_orders"] = []
        for leg in trade.legs:
            o = self.ex.create_order(inst.symbol, "limit", close_side, self._contracts(inst, leg.qty),
                                     self.ex.price_to_precision(inst.symbol, leg.target),
                                     {"reduceOnly": True})
            trade.meta["tp_orders"].append(o["id"])
        return trade

    def _position_contracts(self, inst: Instrument) -> float:
        for p in self.ex.fetch_positions([inst.symbol]):
            if p.get("symbol") == inst.symbol and p.get("contracts"):
                return abs(float(p["contracts"]))
        return 0.0

    def _cancel_all(self, inst: Instrument, trade: Trade) -> None:
        for oid in trade.meta.get("tp_orders", []):
            self._cancel(inst, oid)
        if trade.meta.get("sl_order"):
            self._cancel(inst, trade.meta["sl_order"], trigger=True)

    def sync_trade(self, inst: Instrument, trade: Trade, bar: pd.Series) -> list[Fill]:
        now = pd.Timestamp.now(tz="UTC").to_pydatetime()
        cs = self._contract_size(inst)
        remaining = self._position_contracts(inst) * cs
        fills: list[Fill] = []
        trade.bars += 1

        # Objectifs atteints : on ferme les jambes correspondantes dans le suivi interne
        for n, leg in enumerate(trade.legs, start=1):
            if leg.open and trade.open_qty - leg.qty >= remaining - 1e-9 and remaining > 0:
                leg.open = False
                f = Fill(now, leg.target, leg.qty, f"TP{n}")
                trade.fills.append(f)
                fills.append(f)
                if n == 1 and inst.strategy.breakeven_after_tp1 and not trade.breakeven_done:
                    self._cancel(inst, trade.meta["sl_order"], trigger=True)
                    trade.stop = trade.entry_price
                    trade.breakeven_done = True
                    trade.meta["sl_order"] = self._place_stop(
                        inst, trade.side, self._contracts(inst, remaining), trade.stop)

        if remaining <= 1e-12:
            # Position à zéro : derniers objectifs atteints, ou stop
            self._cancel_all(inst, trade)
            for n, leg in enumerate(trade.legs, start=1):
                if not leg.open:
                    continue
                hit = bar["high"] >= leg.target if trade.side == "long" else bar["low"] <= leg.target
                if hit:
                    fills += trade._close_legs([leg], now, leg.target, f"TP{n}")
            kind = "BE" if trade.breakeven_done else "SL"
            fills += trade.close_all(now, trade.stop, kind)
        elif inst.strategy.max_bars_in_trade and trade.bars >= inst.strategy.max_bars_in_trade:
            self._cancel_all(inst, trade)
            close_side = "sell" if trade.side == "long" else "buy"
            o = self.ex.create_order(inst.symbol, "market", close_side,
                                     self._contracts(inst, remaining), None, {"reduceOnly": True})
            price = float(o.get("average") or self.last_price(inst))
            fills += trade.close_all(now, price, "TIME")
        return fills
