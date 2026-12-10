"""Boucle temps réel : paper, signals ou live."""
from __future__ import annotations

import logging
import time

import pandas as pd

from .brokers import Broker, make_broker
from .config import Config, Instrument
from .notifier import Notifier, fill_message, signal_message
from .position import Trade, build_trade
from .risk import RiskManager
from .strategy import prepare, signal_at

log = logging.getLogger(__name__)


class Engine:
    def __init__(self, cfg: Config, brokers: dict[str, Broker] | None = None):
        self.cfg = cfg
        self.live = cfg.mode == "live"
        self.brokers = brokers or {}
        for inst in cfg.instruments:
            key = self._key(inst)
            if key not in self.brokers:
                self.brokers[key] = make_broker(inst.broker, inst.exchange, cfg.testnet, authenticated=self.live)
        self.paper_equity = cfg.starting_equity
        self.risk = RiskManager(cfg.risk, self.equity())
        self.notifier = Notifier(cfg.telegram or cfg.mode == "signals", cfg.journal_dir)
        self.trades: dict[str, Trade] = {}
        self.last_bar: dict[str, pd.Timestamp] = {}
        self.bar_count: dict[str, int] = {}

    @staticmethod
    def _key(inst: Instrument) -> str:
        return f"{inst.broker}:{inst.exchange}"

    def broker(self, inst: Instrument) -> Broker:
        return self.brokers[self._key(inst)]

    def equity(self) -> float:
        if self.live:
            # Un seul compte supposé ; avec plusieurs brokers, on prend le premier
            return next(iter(self.brokers.values())).equity()
        return self.paper_equity

    def step(self, inst: Instrument) -> None:
        b = self.broker(inst)
        p = inst.strategy
        df = b.candles(inst, p.warmup + 300)
        if df.empty:
            return
        last = df.index[-1]
        if self.last_bar.get(inst.name) == last:
            return  # pas de nouvelle bougie clôturée
        self.last_bar[inst.name] = last
        n = self.bar_count[inst.name] = self.bar_count.get(inst.name, 0) + 1
        bar = df.iloc[-1]

        # 1) Gestion du trade ouvert
        trade = self.trades.get(inst.name)
        if trade is not None:
            if self.live:
                fills = b.sync_trade(inst, trade, bar)
            else:
                fills = trade.on_bar(last.to_pydatetime(), bar["open"], bar["high"], bar["low"], bar["close"],
                                     p.max_bars_in_trade, p.breakeven_after_tp1)
            for f in fills:
                self.notifier.send(fill_message(trade, f))
            if trade.closed:
                if not self.live:
                    self.paper_equity += trade.pnl
                self.risk.on_close(inst.name, trade.pnl, n)
                self.notifier.record(trade)
                del self.trades[inst.name]
            return  # une position à la fois par instrument

        # 2) Recherche d'un nouveau signal
        d = prepare(df, p, inst.sessions)
        sig = signal_at(d, len(d) - 1, p, inst.round_trip_cost_pct)
        if sig is None:
            return
        equity = self.equity()
        ok, why = self.risk.can_trade(inst.name, last.to_pydatetime(), n, equity)
        if not ok:
            log.info("%s: signal ignoré (%s)", inst.name, why)
            return
        spread = b.spread_pct(inst)
        if spread is not None and spread > inst.max_spread_pct:
            log.info("%s: signal ignoré (spread %.4f%%)", inst.name, spread)
            return
        step, min_qty = b.qty_limits(inst)
        qty = self.risk.size(equity, sig, step, min_qty)
        if qty <= 0:
            log.info("%s: signal ignoré (taille sous le minimum)", inst.name)
            return

        if self.live:
            trade = b.open_trade(inst, sig, qty)
        else:
            price = b.last_price(inst)
            slip = inst.slippage_pct / 100
            fill = price * (1 + slip) if sig.side == "long" else price * (1 - slip)
            if (sig.side == "long" and fill <= sig.stop) or (sig.side == "short" and fill >= sig.stop):
                return
            trade = build_trade(inst.name, sig, pd.Timestamp.now(tz="UTC").to_pydatetime(), fill, qty,
                                p.tp_split, inst.fee_pct, inst.slippage_pct, step)
        self.trades[inst.name] = trade
        self.risk.on_open(inst.name, last.to_pydatetime(), equity)
        self.notifier.send(signal_message(trade, self.cfg.mode))

    def run(self) -> None:
        names = ", ".join(i.name for i in self.cfg.instruments)
        self.notifier.send(f"Boussole Bot démarré · mode {self.cfg.mode} · {names}")
        while True:
            for inst in self.cfg.instruments:
                try:
                    self.step(inst)
                except Exception:
                    log.exception("Erreur sur %s", inst.name)
            time.sleep(self.cfg.poll_seconds)
