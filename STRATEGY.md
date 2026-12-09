# STRATEGY.md — BTC Ledger bot

## What the bot does

A causal, rules-based trend trader over ETH, SOL and RAY quoted in BTC, on 15-minute
candles. It starts in BTC, only buys on a confirmed correlated breakout, rides the
trend with a trailing stop, and gets out fast when the trend dies or equity draws down.
It never sees the future: every decision uses only the closes already sent.

## The read on the market

Backtesting on the practice window (1–4 Dec 2026, 288 steps, in the kit) showed:

- One-candle momentum loses badly (the kit's momentum baseline scores 0.62 BTC: it
  churns 440 trades through mean-reverting chop and pays 0.3% per trade).
- The window's gains came in one correlated burst on day 3: all three assets jumped
  together (+1.5–3% in two steps) and kept rising for ~60 steps. Before that, two days
  of flat chop where every asset's 6-step return stayed inside ±1%.
- 15-minute returns are slightly mean-reverting (lag-1 autocorrelation about −0.15),
  so short-horizon signals are noise; multi-hour trends are what persist.

## Rules

1. **Breakout entry.** When every asset's 6-step (90-minute) return is above +1.00%,
   buy 100% of holdings in the asset with the strongest 12-step (3-hour) return.
   The all-three requirement is the filter: it fired only during the day-3 burst in the
   practice window, never in the chop.
2. **Probe.** One single 20% buy when every asset's 6-step return is above +0.50%,
   so the entry always carries at least one filled trade even in a flat window (an
   entry with no filled trade takes no prize, however good its score).
3. **Late fallback.** If nothing has traded by step 250, buy 20% of ETH, for the same
   reason.
4. **Exits.** Sell 100% when the held asset's close falls 3% below the highest close
   since entry (trailing stop), or when its 24-step (6-hour) return turns negative.
   A 3% equity drawdown guard sells everything at once.
5. **One position at a time.** A buy is only placed when the bot holds nothing in that
   asset and the spend fits the BTC balance less the buys still waiting to fill, exactly
   as the replay checks it.

## Why this shape

The score is final BTC times (1 − worst drawdown), so a smooth equity curve matters
as much as the final balance. Sitting in BTC through chop costs nothing; catching a
correlated rally with full size and cutting losers at −3% gives an asymmetric payoff:
about 1.04 on the practice window, about 1.00 in a flat or falling window, and never
a large drawdown from whipsaws.

## Local verification (practice window)

- Exact replay of the kit's rules (integer pBTC arithmetic, same as the harness):
  score 1.0435 BTC, final 1.0691 BTC, worst drawdown 2.40%, 1 filled trade.
- Buy-and-hold ETH for reference: 1.0689; kit momentum baseline: 0.6209.
- Reversed window (crash-shaped stress test): 0.9969 with 2 filled trades.
- Chop-only window: 0.9987 with 2 filled trades (probe + fallback).
- Two runs of the bot on the practice lines: byte-identical decisions.

## Implementation notes

- Python 3.13 standard library only, no network, no files, no randomness, no clock.
- All arithmetic is integer: returns in basis points, amounts in pBTC, quantities in
  10^-12 units. Two runs therefore give byte-equal answers.
- The bot mirrors the replay ledger itself (BTC balance, positions, pending fills,
  latest closes) from the lines it has seen, so its affordability checks match the
  grader's: a pending buy counts as waiting spend until its fill is seen at the next
  step's open, and a pending sell counts against the position it will close.
- A line it cannot parse, or with a bad asset, timestamp or price, is answered with a
  hold, so the bot stays in lockstep whatever comes.
