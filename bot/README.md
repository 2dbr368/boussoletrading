# Boussole Bot : scalping BTC et or

Bot de scalping en Python pour **BTC** et **l'or**, qui produit des signaux au format
Boussole Trading (entrée, stop loss, TP1/TP2/TP3, raison) et peut les exécuter.

- **BTC** : perpétuel `BTC/USDT:USDT` sur OKX (via [ccxt], d'autres exchanges sont possibles).
- **Or** : perpétuel `XAU/USDT:USDT` sur OKX, ou `XAUUSD` chez un broker forex via MetaTrader 5 (Windows).

> ⚠️ Le scalping avec effet de levier peut faire perdre tout le capital engagé.
> Le bot démarre en mode **paper** (ordres simulés). Les résultats passés ou simulés
> ne garantissent rien. Voir « Résultats du backtest » ci-dessous avant toute mise en réel.

## Installation

```bash
cd bot
python -m venv .venv && source .venv/bin/activate   # Windows : .venv\Scripts\activate
pip install -r requirements.txt
cp config.example.yaml config.yaml
cp .env.example .env        # clés API et Telegram, jamais committées
```

## Utilisation

```bash
python -m boussole_bot download --days 30     # bougies OKX -> data/
python -m boussole_bot backtest               # stats + reports/<instrument>_trades.csv
python -m boussole_bot run                    # boucle temps réel (mode de config.yaml)
python -m pytest -q tests                     # tests
```

Modes (`mode:` dans `config.yaml`) :

| Mode      | Ordres                      | Usage                                           |
|-----------|-----------------------------|-------------------------------------------------|
| `paper`   | simulés sur les prix réels  | par défaut, pour valider la stratégie en direct |
| `signals` | aucun                       | publie les fiches sur Telegram (canal VIP)      |
| `live`    | réels chez le broker        | `testnet: true` d'abord (OKX démo)              |

## Stratégie : pullback dans la tendance

Évaluée à la clôture de chaque bougie (1 minute par défaut).

1. **Tendance** : EMA50 au-dessus de l'EMA200, prix au-dessus de l'EMA200 et du VWAP du jour (inverse en vente).
2. **Pullback** : le prix a touché l'EMA21 dans les 6 dernières bougies et le RSI(7) est passé sous 40.
3. **Déclencheur** : le RSI(7) recroise 50, bougie dans le sens de la tendance, clôture au-delà de l'EMA21.
4. **Filtres** : volatilité (ATR en % du prix), sessions horaires (or : ouverture de Londres et de New York), spread maximal.
5. **Stop** : derrière le plus bas/haut des 5 dernières bougies, entre 0.8 et 2 ATR.
6. **Objectifs** : TP1 = 1R (50 %), TP2 = 2R (30 %), TP3 = 3R (20 %). Stop au point d'entrée après TP1. Sortie au bout de 45 bougies.
7. **Filtre de coût** : signal refusé si frais + slippage aller-retour dépassent 20 % du risque (`max_cost_r`).

## Gestion du risque

- 0.5 % du capital risqué par trade, levier plafonné à 5x.
- Arrêt pour la journée à −2 % (global), après 3 pertes consécutives ou 12 trades (par instrument).
- Pause de 5 bougies après une perte.
- Une seule position à la fois par instrument.

## Résultats du backtest (OKX, 10/11 → 10/12/2026, bougies 1 min)

Hypothèses : frais taker 0.05 % par côté, slippage 0.01 %, stop pris en premier si stop
et objectif sont touchés dans la même bougie.

| Configuration                        | Trades | Gain | Profit factor | Rendement | Drawdown max |
|--------------------------------------|-------:|-----:|--------------:|----------:|-------------:|
| BTC 1m, **sans** filtre de coût      | 202    | 46 % | 0.49          | −28 %     | −28 %        |
| BTC 1m, filtre de coût 0.2 (défaut)  | 9      | 78 % | 3.58          | +3.1 %    | −1 %         |
| Or 1m, sans filtre de coût           | 20     | 40 % | 0.27          | −6 %      | −8 %         |
| Or 1m, filtre de coût 0.2 (défaut)   | 0      | –    | –             | 0 %       | 0 %          |

Ce que ça dit :

- **Les frais sont l'ennemi n°1 du scalping.** Sans filtre, la stratégie est légèrement
  gagnante sur BTC *avant* frais, mais les frais (≈ 4 500 $ sur 10 000 $) effacent tout.
- **Avec le filtre de coût**, le bot ne prend que les setups dont le stop est assez large :
  résultat positif, mais **9 trades ne prouvent rien**. Il faut des mois de données et de paper trading.
- **L'or sur OKX en 1 min** : la volatilité est trop faible face aux frais taker, le filtre bloque tout.
  Pistes : un compte MT5 « raw spread » (coût ≈ 0.01–0.02 %), des ordres limites (frais maker),
  ou une unité de temps plus longue (5–15 min).

## Structure

```
bot/
├── config.example.yaml       paramètres (stratégie, risque, instruments)
├── boussole_bot/
│   ├── strategy.py           signaux
│   ├── indicators.py         EMA, RSI, ATR, VWAP
│   ├── risk.py               taille de position, garde-fous
│   ├── position.py           suivi TP1/TP2/TP3, stop, break-even
│   ├── backtest.py           backtest bougie par bougie
│   ├── engine.py             boucle temps réel (paper / signals / live)
│   ├── notifier.py           messages Telegram + journal CSV
│   ├── data.py               téléchargement, CSV, rééchantillonnage
│   └── brokers/              ccxt (OKX…) et MetaTrader 5
└── tests/
```

## Avant de passer en réel

1. Laisser tourner en `paper` plusieurs semaines et comparer au backtest (`journal/trades.csv`).
2. Passer en `live` avec `testnet: true` sur le compte démo OKX : vérifier stop, TP et break-even côté exchange.
3. Régler levier et mode de marge (isolée conseillée) dans l'interface OKX.
4. Clés API **sans droit de retrait**, restreintes à l'IP du serveur.
5. Commencer avec un petit capital.

L'exécution live (ccxt et MT5) est écrite mais **n'a pas encore été testée sur un compte**.

[ccxt]: https://github.com/ccxt/ccxt
