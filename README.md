# btc-ledger

[![make.fun · u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4?utm_source=github&utm_medium=readme&utm_campaign=u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)
[![rank](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/salim2242005/btc-ledger/rank.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)
[![reward](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/salim2242005/btc-ledger/reward.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4?utm_source=github&utm_medium=readme&utm_campaign=u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)

Entry for the make.fun bounty
[BTC Ledger: Trade 3 Assets, Keep the Most BTC](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)
— a causal trend-trading bot in Python 3.13, standard library only, that reads one
15-minute candle per line and answers with a buy, sell or hold.

## How it works

Stay in BTC through chop; buy only on a confirmed correlated breakout. The bot buys
100% of holdings in the strongest asset when every asset's 6-step (90-minute) return
is above +1%, because real moves in this market arrive as all three assets jumping
together, while 15-minute returns on their own are slightly mean-reverting and churn
a one-candle momentum bot to death on fees. Exits are a 3% trailing stop, an exit
when the held asset's 24-step return turns negative, and a 3% equity drawdown guard.
A single 20% probe on a weaker signal and a late fallback buy guarantee the entry
always carries at least one filled trade. See [STRATEGY.md](STRATEGY.md) for the full
write-up and the backtest numbers.

## How to run

Requires Python 3.13, no packages to install, no network, no secrets.

The grader runs `python3 -P -s /bot/main.py` with this repository mounted at `/bot`.
It reads candle lines from stdin and writes one decision per line to stdout:

```sh
python3 main.py < candles.jsonl > decisions.jsonl
```

## Verification

- Exact replay of the kit's rules (integer pBTC arithmetic, same as the harness) on
  the practice window (1–4 Dec 2026, 288 steps): score **1.0435 BTC**, final
  **1.0691 BTC**, worst drawdown **2.40%**, 1 filled trade.
- Same replay, reversed window (crash-shaped stress test): 0.9969 with 2 trades.
- Same replay, chop-only window: 0.9987 with 2 trades.
- Kit momentum baseline for reference on the same window: 0.6209.
- Two runs of the bot on the practice lines: byte-identical decisions.
