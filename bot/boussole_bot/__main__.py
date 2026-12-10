"""Ligne de commande.

  python -m boussole_bot download  --config config.yaml --days 7
  python -m boussole_bot backtest  --config config.yaml [--csv data/BTC.csv] [--instrument BTC]
  python -m boussole_bot run       --config config.yaml
"""
from __future__ import annotations

import argparse
import logging
from pathlib import Path

from .backtest import run_backtest
from .config import load_config


def _load_env() -> None:
    try:
        from dotenv import load_dotenv
        load_dotenv()
    except ImportError:
        pass


def cmd_download(args, cfg) -> None:
    from .brokers import make_broker
    from .data import fetch_history, save_csv

    for inst in cfg.instruments:
        if args.instrument and inst.name != args.instrument:
            continue
        if inst.broker != "ccxt":
            print(f"{inst.name}: téléchargement uniquement via ccxt (exporter un CSV depuis MT5)")
            continue
        b = make_broker("ccxt", inst.exchange, testnet=False)
        df = fetch_history(b.ex, inst.symbol, inst.timeframe, args.days)
        path = Path(args.out) / f"{inst.name}_{inst.timeframe}.csv"
        save_csv(df, path)
        print(f"{inst.name}: {len(df)} bougies -> {path}")


def cmd_backtest(args, cfg) -> None:
    from .data import load_csv

    for inst in cfg.instruments:
        if args.instrument and inst.name != args.instrument:
            continue
        path = Path(args.csv) if args.csv else Path(args.out) / f"{inst.name}_{inst.timeframe}.csv"
        if not path.exists():
            print(f"{inst.name}: {path} introuvable (lancer d'abord `download`)")
            continue
        df = load_csv(path)
        res = run_backtest(df, inst, cfg.risk, cfg.starting_equity)
        print(f"\n=== {inst.name} · {df.index[0]:%Y-%m-%d %H:%M} -> {df.index[-1]:%Y-%m-%d %H:%M} "
              f"({len(df)} bougies) ===")
        for k, v in res.stats.items():
            print(f"  {k:18s} {v}")
        rep = Path("reports")
        rep.mkdir(exist_ok=True)
        res.trades_df().to_csv(rep / f"{inst.name}_trades.csv", index=False)
        res.equity.to_csv(rep / f"{inst.name}_equity.csv", header=["equity"])
        print(f"  -> reports/{inst.name}_trades.csv")


def cmd_run(args, cfg) -> None:
    from .engine import Engine

    if cfg.mode == "live" and not args.yes:
        ans = input(f"Mode LIVE ({'testnet' if cfg.testnet else 'COMPTE RÉEL'}). Taper OUI pour continuer : ")
        if ans.strip() != "OUI":
            return
    Engine(cfg).run()


def main() -> None:
    ap = argparse.ArgumentParser(prog="boussole_bot")
    ap.add_argument("command", choices=["download", "backtest", "run"])
    ap.add_argument("--config", default="config.yaml")
    ap.add_argument("--instrument", help="limiter à un instrument (BTC, GOLD...)")
    ap.add_argument("--days", type=float, default=7)
    ap.add_argument("--csv", help="fichier de bougies pour le backtest")
    ap.add_argument("--out", default="data")
    ap.add_argument("--yes", action="store_true", help="pas de confirmation en live")
    ap.add_argument("-v", "--verbose", action="store_true")
    args = ap.parse_args()

    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    _load_env()
    cfg = load_config(args.config)
    {"download": cmd_download, "backtest": cmd_backtest, "run": cmd_run}[args.command](args, cfg)


if __name__ == "__main__":
    main()
