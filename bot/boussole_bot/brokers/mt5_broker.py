"""Broker MetaTrader 5 (or XAUUSD chez un broker forex). Windows uniquement.

Chaque trade est ouvert en autant de positions que d'objectifs (une par TP),
toutes avec le même stop : c'est la façon standard de gérer des sorties
partielles sur MT5. Après TP1, le stop des positions restantes passe à l'entrée.
"""
from __future__ import annotations

import os

import pandas as pd

from ..config import Instrument
from ..position import Fill, Trade, build_trade
from ..strategy import Signal
from .base import Broker

MAGIC = 26_1210


class Mt5Broker(Broker):
    def __init__(self):
        try:
            import MetaTrader5 as mt5  # type: ignore
        except ImportError as e:
            raise RuntimeError("Le paquet MetaTrader5 n'est disponible que sous Windows "
                               "(pip install MetaTrader5) avec le terminal MT5 installé.") from e
        self.mt5 = mt5
        kwargs = {}
        if os.environ.get("MT5_LOGIN"):
            kwargs = dict(login=int(os.environ["MT5_LOGIN"]), password=os.environ.get("MT5_PASSWORD", ""),
                          server=os.environ.get("MT5_SERVER", ""))
        if not mt5.initialize(**kwargs):
            raise RuntimeError(f"Connexion MT5 impossible: {mt5.last_error()}")

    def _info(self, inst: Instrument):
        info = self.mt5.symbol_info(inst.symbol)
        if info is None or (not info.visible and not self.mt5.symbol_select(inst.symbol, True)):
            raise RuntimeError(f"Symbole {inst.symbol} introuvable")
        return info

    def _tf(self, tf: str):
        return {"1m": self.mt5.TIMEFRAME_M1, "3m": self.mt5.TIMEFRAME_M3, "5m": self.mt5.TIMEFRAME_M5,
                "15m": self.mt5.TIMEFRAME_M15}[tf]

    def candles(self, inst: Instrument, limit: int) -> pd.DataFrame:
        rates = self.mt5.copy_rates_from_pos(inst.symbol, self._tf(inst.timeframe), 1, limit)  # 1 = exclut la bougie en cours
        df = pd.DataFrame(rates)
        # L'heure MT5 est celle du serveur du broker : conversion en UTC
        df["ts"] = pd.to_datetime(df["time"], unit="s", utc=True) - pd.Timedelta(hours=inst.server_utc_offset_hours)
        df = df.rename(columns={"tick_volume": "volume"}).set_index("ts")
        return df[["open", "high", "low", "close", "volume"]].astype(float)

    def last_price(self, inst: Instrument) -> float:
        t = self.mt5.symbol_info_tick(inst.symbol)
        return (t.bid + t.ask) / 2

    def spread_pct(self, inst: Instrument) -> float | None:
        t = self.mt5.symbol_info_tick(inst.symbol)
        return (t.ask - t.bid) / ((t.ask + t.bid) / 2) * 100

    def qty_limits(self, inst: Instrument) -> tuple[float, float]:
        i = self._info(inst)
        return i.volume_step * i.trade_contract_size, i.volume_min * i.trade_contract_size

    def equity(self) -> float:
        return float(self.mt5.account_info().equity)

    def _send(self, request: dict):
        r = self.mt5.order_send(request)
        if r is None or r.retcode != self.mt5.TRADE_RETCODE_DONE:
            raise RuntimeError(f"Ordre MT5 refusé: {r}")
        return r

    def open_trade(self, inst: Instrument, signal: Signal, qty: float) -> Trade:
        info = self._info(inst)
        tick = self.mt5.symbol_info_tick(inst.symbol)
        is_long = signal.side == "long"
        price = tick.ask if is_long else tick.bid
        step, _ = self.qty_limits(inst)
        trade = build_trade(inst.name, signal, pd.Timestamp.now(tz="UTC").to_pydatetime(), price,
                            qty, inst.strategy.tp_split, inst.fee_pct, 0.0, step)
        tickets = []
        for n, leg in enumerate(trade.legs, start=1):
            r = self._send({
                "action": self.mt5.TRADE_ACTION_DEAL, "symbol": inst.symbol,
                "volume": round(leg.qty / info.trade_contract_size, 2),
                "type": self.mt5.ORDER_TYPE_BUY if is_long else self.mt5.ORDER_TYPE_SELL,
                "price": price, "sl": round(trade.stop, info.digits), "tp": round(leg.target, info.digits),
                "deviation": 20, "magic": MAGIC, "comment": f"boussole#{trade.id} TP{n}",
                "type_time": self.mt5.ORDER_TIME_GTC, "type_filling": self.mt5.ORDER_FILLING_IOC,
            })
            tickets.append(r.order)
        trade.meta["tickets"] = tickets
        return trade

    def sync_trade(self, inst: Instrument, trade: Trade, bar: pd.Series) -> list[Fill]:
        now = pd.Timestamp.now(tz="UTC").to_pydatetime()
        open_tickets = {p.ticket for p in (self.mt5.positions_get(symbol=inst.symbol) or []) if p.magic == MAGIC}
        fills: list[Fill] = []
        trade.bars += 1
        for n, (leg, ticket) in enumerate(zip(trade.legs, trade.meta["tickets"]), start=1):
            if leg.open and ticket not in open_tickets:
                hit_tp = (bar["high"] >= leg.target) if trade.side == "long" else (bar["low"] <= leg.target)
                kind = f"TP{n}" if hit_tp else ("BE" if trade.breakeven_done else "SL")
                leg.open = False
                f = Fill(now, leg.target if hit_tp else trade.stop, leg.qty, kind)
                trade.fills.append(f)
                fills.append(f)
                if kind == "TP1" and inst.strategy.breakeven_after_tp1 and not trade.breakeven_done:
                    trade.stop, trade.breakeven_done = trade.entry_price, True
                    for leg2, t2 in zip(trade.legs, trade.meta["tickets"]):
                        if leg2.open and t2 in open_tickets:
                            self._send({"action": self.mt5.TRADE_ACTION_SLTP, "position": t2,
                                        "symbol": inst.symbol, "sl": trade.stop, "tp": leg2.target})
        if not trade.closed and inst.strategy.max_bars_in_trade and trade.bars >= inst.strategy.max_bars_in_trade:
            tick = self.mt5.symbol_info_tick(inst.symbol)
            for p in self.mt5.positions_get(symbol=inst.symbol) or []:
                if p.ticket in trade.meta["tickets"]:
                    is_buy = p.type == self.mt5.POSITION_TYPE_BUY
                    self._send({"action": self.mt5.TRADE_ACTION_DEAL, "symbol": inst.symbol, "volume": p.volume,
                                "type": self.mt5.ORDER_TYPE_SELL if is_buy else self.mt5.ORDER_TYPE_BUY,
                                "position": p.ticket, "price": tick.bid if is_buy else tick.ask,
                                "deviation": 20, "magic": MAGIC, "type_filling": self.mt5.ORDER_FILLING_IOC})
            fills += trade.close_all(now, self.last_price(inst), "TIME")
        return fills
