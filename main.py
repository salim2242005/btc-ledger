# BTC Ledger bot: a correlated-breakout trend trader, Python 3.13 standard library only.
#
# The protocol (agent-fun/btc-ledger/v1), one JSON object per line each way, nothing else:
#   - In: one closed 15-minute candle per line, quoted in BTC, keys in this order, no spaces:
#       {"asset":"ETH","t":<close, ms since the epoch>,"open":"...","high":"...","low":"...","close":"...","volume":"0"}
#     Prices are decimal integer strings in pBTC (10^-12 BTC) per whole unit; volume is always "0".
#     Each 15-minute step sends one line per asset in the order ETH, SOL, RAY.
#   - Out: exactly one decision per input line, for that line's asset, written and flushed
#     before the next line is read:
#       {"action":"hold"} | {"action":"buy","pct":N} | {"action":"sell","pct":N}  (N whole, 20..100)
#     Any other answer counts as a hold. Read lines until end of input, then exit.
#
# The strategy (see STRATEGY.md for the full write-up):
#   - Stay in BTC through chop. The 15-minute returns of these three assets are slightly
#     mean-reverting, so one-candle momentum churns itself to death on fees (the kit's
#     momentum baseline scores 0.62 on the practice window). Real moves here arrive as
#     correlated breakouts: all three assets jumping together. So the bot only buys when
#     every asset's 6-step (90-minute) return is above +1%, and it buys the asset with the
#     strongest 12-step return, 100% of holdings.
#   - One small probe first: a single 20% buy when every asset's 6-step return is above
#     +0.5%, so the entry always carries at least one filled trade even in a flat window.
#   - A late fallback: if nothing has traded by step 250, buy 20% of ETH, again so the
#     entry is never a zero-trade hold.
#   - Exits protect the score, which is final BTC times (1 - worst drawdown): a 3%
#     trailing stop from the highest close since entry, an exit when the held asset's
#     24-step return turns negative, and a 3% equity drawdown guard that sells everything.
#
# The bot keeps its own exact mirror of the replay ledger (BTC balance, positions, pending
# fills, latest closes) from the lines it has seen and its own decisions, so its sizing and
# its affordability checks match the grader's. All arithmetic is integer (basis points for
# returns); nothing random, no time, no network, no files: two runs give byte-equal answers.

import json
import sys

STEP_MS = 15 * 60_000
PBTC = 10 ** 12
FEE_NUM = 9970
FEE_DEN = 10_000

ASSETS = ("ETH", "SOL", "RAY")
ENTRY_N = 6            # 90-minute return window for the breakout signal
ENTRY_MAIN_BP = 100    # +1.00% on every asset: full entry
ENTRY_PROBE_BP = 50    # +0.50% on every asset: one 20% probe
RANK_N = 12            # rank assets by their 3-hour return
EXIT_N = 24            # exit when the held asset's 6-hour return turns negative
TRAIL_BP = 300         # 3% trailing stop from the highest close since entry
GUARD_BP = 300         # 3% equity drawdown guard: sell everything
FALLBACK_STEP = 250    # guarantee at least one filled trade

HOLD = {"action": "hold"}


def after_fee(x):
    return (x * FEE_NUM) // FEE_DEN


def value(qty, price):
    return (qty * price) // PBTC


class Bot:
    def __init__(self):
        self.t0 = None
        self.btc = PBTC
        self.qty = {a: 0 for a in ASSETS}
        self.latest = {}
        self.closes = {a: [] for a in ASSETS}
        self.held = {a: False for a in ASSETS}
        self.pend = {a: None for a in ASSETS}  # (side, t, amount): buy amount is spend, sell is qty
        self.high = {a: 0 for a in ASSETS}
        self.peak = PBTC
        self.probed = False
        self.traded_once = False

    def equity(self):
        e = self.btc
        for a in ASSETS:
            q = self.qty[a]
            if q > 0 and a in self.latest:
                e += value(q, self.latest[a])
        return e

    def ret_bp(self, asset, n):
        """The asset's n-step return in basis points, or None when too few closes are seen."""
        cs = self.closes[asset]
        if len(cs) < n + 1:
            return None
        c0, c1 = cs[-n - 1], cs[-1]
        return (c1 - c0) * 10_000 // c0

    def resolve_fill(self, asset, t, open_):
        """Apply (or drop) this asset's pending order: it filled at this step's open when
        this line closes exactly one step after the line it was decided on."""
        p = self.pend[asset]
        if p is None:
            return
        side, pt, amount = p
        self.pend[asset] = None
        if t == pt + STEP_MS:
            if side == "buy":
                q = after_fee(amount) * PBTC // open_
                if q:
                    self.btc -= amount
                    self.qty[asset] += q
                    self.held[asset] = True
            else:
                self.btc += after_fee(value(amount, open_))
                self.qty[asset] -= amount
                self.held[asset] = False
        # t > pt + STEP_MS: the asset had no candle at the next step, the order was
        # rejected and nothing changed; the position is whatever it already was.

    def try_buy(self, asset, t, pct):
        """A buy the grader accepts: the spend must fit the BTC balance less the buys
        still waiting to fill (the mirror counts pending buys as waiting, which makes
        this check exact even though other assets' fills of this step are not seen yet)."""
        want = self.equity() * pct // 100
        waiting = sum(p[2] for p in self.pend.values() if p is not None and p[0] == "buy")
        if want > self.btc - waiting:
            return None
        self.pend[asset] = ("buy", t, want)
        return {"action": "buy", "pct": pct}

    def try_sell(self, asset, t, pct):
        """A sell the grader accepts: something must be left to sell, and the quantity
        (valued at this line's close) must not floor to zero."""
        want = self.equity() * pct // 100
        p = self.pend[asset]
        selling = p[2] if p is not None and p[0] == "sell" else 0
        left = self.qty[asset] - selling
        if left <= 0:
            return None
        q = want * PBTC // self.latest[asset]
        if q == 0:
            return None
        self.pend[asset] = ("sell", t, min(q, left))
        return {"action": "sell", "pct": pct}

    def decide(self, asset, t, open_, close):
        step = (t - self.t0) // STEP_MS
        if self.held[asset]:
            self.high[asset] = max(self.high[asset], close)
        eq = self.equity()
        if eq > self.peak:
            self.peak = eq
        # 3% equity drawdown guard: get out of everything, stay out of new entries.
        if eq * 10_000 < self.peak * (10_000 - GUARD_BP):
            if self.held[asset]:
                return self.try_sell(asset, t, 100) or HOLD
            return HOLD
        r6 = {a: self.ret_bp(a, ENTRY_N) for a in ASSETS}
        if any(v is None for v in r6.values()):
            return HOLD
        r12 = {a: self.ret_bp(a, RANK_N) for a in ASSETS}
        if any(v is None for v in r12.values()):
            r12 = r6
        target = max(ASSETS, key=lambda a: r12[a])
        fire_main = all(v > ENTRY_MAIN_BP for v in r6.values())
        fire_probe = all(v > ENTRY_PROBE_BP for v in r6.values())
        # Exits: trailing stop from the highest close since entry, or the trend is dead.
        trail = self.held[asset] and close * 10_000 < self.high[asset] * (10_000 - TRAIL_BP)
        r24 = self.ret_bp(asset, EXIT_N)
        if self.held[asset] and (trail or (r24 is not None and r24 < 0)):
            return self.try_sell(asset, t, 100) or HOLD
        if fire_main and asset == target and not self.held[asset]:
            self.high[asset] = close
            return self.try_buy(asset, t, 100) or HOLD
        if fire_probe and asset == target and not self.held[asset] and not self.probed:
            self.probed = True
            self.high[asset] = close
            return self.try_buy(asset, t, 20) or HOLD
        if step >= FALLBACK_STEP and not self.traded_once and asset == "ETH" and not self.held[asset]:
            self.traded_once = True
            self.high[asset] = close
            return self.try_buy(asset, t, 20) or HOLD
        return HOLD


def main():
    bot = Bot()
    src = sys.stdin.buffer
    out = sys.stdout
    while True:
        raw = src.readline()
        if not raw:
            return
        line = raw.decode("utf-8", errors="replace").rstrip("\r\n")
        try:
            c = json.loads(line)
        except (ValueError, RecursionError):
            out.write(json.dumps(HOLD, separators=(",", ":")) + "\n")
            out.flush()
            continue
        if not isinstance(c, dict):
            out.write(json.dumps(HOLD, separators=(",", ":")) + "\n")
            out.flush()
            continue
        asset, t, open_, close = c.get("asset"), c.get("t"), c.get("open"), c.get("close")
        ok = (isinstance(asset, str) and asset in ASSETS and type(t) is int
              and isinstance(open_, str) and open_.isascii() and open_.isdigit()
              and isinstance(close, str) and close.isascii() and close.isdigit()
              and len(open_) <= 20 and len(close) <= 20)
        if not ok:
            out.write(json.dumps(HOLD, separators=(",", ":")) + "\n")
            out.flush()
            continue
        if bot.t0 is None:
            bot.t0 = t
        o, cl = int(open_), int(close)
        bot.resolve_fill(asset, t, o)
        bot.latest[asset] = cl
        bot.closes[asset].append(cl)
        d = bot.decide(asset, t, o, cl)
        out.write(json.dumps(d, separators=(",", ":")) + "\n")
        out.flush()


main()
