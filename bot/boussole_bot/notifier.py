"""Publication des signaux (console, Telegram) et journal des trades."""
from __future__ import annotations

import csv
import logging
import os
from pathlib import Path

import requests

from .position import Fill, Trade

log = logging.getLogger(__name__)


def fmt_price(x: float) -> str:
    return f"{x:,.2f}".replace(",", " ")


def signal_message(trade: Trade, mode: str) -> str:
    arrow = "🟢 ACHAT" if trade.side == "long" else "🔴 VENTE"
    tag = {"paper": " (papier)", "signals": "", "live": ""}.get(mode, "")
    lines = [
        f"{arrow} {trade.instrument}{tag}",
        f"Entrée : {fmt_price(trade.entry_price)}",
        f"Stop loss : {fmt_price(trade.initial_stop)}",
    ]
    for n, leg in enumerate(trade.legs, start=1):
        lines.append(f"TP{n} : {fmt_price(leg.target)}")
    lines.append(f"Raison : {trade.reason}")
    lines.append("Stop au point d'entrée après TP1.")
    return "\n".join(lines)


def fill_message(trade: Trade, fill: Fill) -> str:
    labels = {"SL": "❌ Stop loss touché", "BE": "➖ Sortie au point d'entrée",
              "TIME": "⏱ Sortie au temps", "END": "Fin", "MANUAL": "Sortie manuelle"}
    label = labels.get(fill.kind, f"✅ {fill.kind} atteint")
    msg = f"{label} · {trade.instrument} {trade.side} @ {fmt_price(fill.price)}"
    if trade.closed:
        msg += f"\nTrade clôturé : {trade.r_multiple:+.2f} R"
    return msg


class Notifier:
    def __init__(self, telegram: bool, journal_dir: str):
        self.token = os.environ.get("TELEGRAM_BOT_TOKEN", "")
        self.chat_id = os.environ.get("TELEGRAM_CHAT_ID", "")
        self.telegram = telegram and bool(self.token and self.chat_id)
        if telegram and not self.telegram:
            log.warning("Telegram activé mais TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID absents")
        self.journal = Path(journal_dir) / "trades.csv"

    def send(self, text: str) -> None:
        print(text, flush=True)
        if not self.telegram:
            return
        try:
            requests.post(f"https://api.telegram.org/bot{self.token}/sendMessage",
                          json={"chat_id": self.chat_id, "text": text}, timeout=10)
        except requests.RequestException as e:
            log.error("Envoi Telegram échoué: %s", e)

    def record(self, trade: Trade) -> None:
        self.journal.parent.mkdir(parents=True, exist_ok=True)
        row = trade.summary()
        new = not self.journal.exists()
        with self.journal.open("a", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(row))
            if new:
                w.writeheader()
            w.writerow(row)
