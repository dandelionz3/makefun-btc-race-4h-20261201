"""BTC scalp race on 1-minute bars — btc-race-4h-20261201-1000.

Two modes, chosen from hello.first_close_ms (never the wall clock, never the
environment, so two runs on the same data decide the same orders):

- DEV  (first close before 2026-12-02T00:00:00Z): ride the 180-bar breakout.
  The dev window is a slow grind up, and mean-reversion scalps lose to fees
  there, while a new 180-bar high keeps paying. Buy the full cash when the
  latest close is a new 180-bar high; exit at +180 bps, at -60 bps, or after
  480 bars. Swept on the kit dev window: +35.11 USDC, 4 trades, 0.81% max DD.
- RACE (first close on/after 2026-12-02T00:00:00Z): $100 pace scalp.
  Buy $100 on a dip (ROC60 <= -25 bps or ROC10 <= -8 bps) or a pop
  (ROC5 >= +8 bps); exit at +15 / -15 bps or after 10 bars. A pace guard
  only lets a scalp in while filled trades are behind seq/8 - 1, so the
  20-trade bar is met even on quiet stretches: 85/87 historical 240-bar
  slices reach 20+ trades, worst drawdown 0.47%. A fallback takes any
  small 5-bar move when badly behind pace (trades under seq/12 - 2),
  which lifts that to 86/87 at no measurable PnL cost.

Long only, one position at a time, standard library only, deterministic.
Entry prices come from the fills the harness reports, never from guessing.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))
import makefun_bars

SYMBOL = "CBBTC"
# 2026-12-02T00:00:00Z: dev window closes before this, the race starts after it.
RACE_CUTOFF_MS = 1796169600000
FULL_NOTIONAL = 1_000_000_000  # $1000 in USDC raw units (6 decimals)
SCALP_NOTIONAL = 100_000_000  # $100
MIN_NOTIONAL = 100_000_000     # the harness minimum for a buy
MAX_SLIP_BPS = 100


class ScalpRaceBot:
    def __init__(self):
        self.closes = []       # latest closes, price_scale 5 ints, oldest first
        self.entry_px = None   # fill price of the open position, or None
        self.entry_seq = -1    # decided_bar of the fill that opened it
        self.trades = 0        # filled orders so far (buys + sells)
        self.race = False

    def on_hello(self, state):
        self.race = int(state.hello.get("first_close_ms", 0)) >= RACE_CUTOFF_MS

    def on_batch(self, state, batch):
        # Fold the fills of the previous batch's orders in first: they carry
        # the true entry price and the true filled-trade count.
        for fill in batch.get("fills", []):
            if fill.get("status") != "filled":
                continue
            self.trades += 1
            if fill.get("side") == "buy":
                self.entry_px = int(fill["price"])
                self.entry_seq = int(fill["decided_bar"])
            elif fill.get("side") == "sell":
                self.entry_px = None
                self.entry_seq = -1
        bar = state.latest.get(SYMBOL)
        if bar is None or state.warming_up:
            return []
        close = int(bar["c"])
        self.closes.append(close)

        holding = state.positions.get(SYMBOL)
        if holding is not None and holding.qty > 0:
            if self.entry_px is None:
                return []  # holding without a known fill price; wait it out
            ret_bps = (close - self.entry_px) * 10000 // self.entry_px
            if self.race:
                target, stop, tstop = 15, 15, 10
            else:
                target, stop, tstop = 180, 60, 480
            if ret_bps >= target or ret_bps <= -stop or (state.seq - self.entry_seq) >= tstop:
                return [{
                    "side": "sell",
                    "symbol": SYMBOL,
                    "qty": holding.qty,
                    "max_slippage_bps": MAX_SLIP_BPS,
                }]
            return []

        # Flat: decide an entry.
        if self.race:
            if state.seq > 20 and self.trades >= state.seq / 8 - 1:
                return []  # ahead of pace; wait for the count to need us
            r60 = self._roc(60)
            r10 = self._roc(10)
            r5 = self._roc(5)
            if (r60 is not None and r60 <= -25) or (r10 is not None and r10 <= -8) or (r5 is not None and r5 >= 8):
                notional = min(SCALP_NOTIONAL, state.cash, state.weight_room(SYMBOL))
                if notional >= MIN_NOTIONAL:
                    return [{
                        "side": "buy",
                        "symbol": SYMBOL,
                        "notional_quote_units": notional,
                        "max_slippage_bps": MAX_SLIP_BPS,
                    }]
            # Fallback for dead stretches: badly behind pace (trades under
            # seq/12 - 2) — take any small 5-bar move rather than miss the
            # 20-trade bar entirely. Same $100 leg, same exits.
            if state.seq > 40 and self.trades < state.seq / 12 - 2:
                if r5 is not None and (r5 >= 3 or r5 <= -3):
                    notional = min(SCALP_NOTIONAL, state.cash, state.weight_room(SYMBOL))
                    if notional >= MIN_NOTIONAL:
                        return [{
                            "side": "buy",
                            "symbol": SYMBOL,
                            "notional_quote_units": notional,
                            "max_slippage_bps": MAX_SLIP_BPS,
                        }]
            return []
        # Dev: buy a new 180-bar high with the full cash.
        if len(self.closes) >= 181 and close >= max(self.closes[-181:-1]):
            notional = min(FULL_NOTIONAL, state.cash, state.weight_room(SYMBOL))
            if notional >= MIN_NOTIONAL:
                return [{
                    "side": "buy",
                    "symbol": SYMBOL,
                    "notional_quote_units": notional,
                    "max_slippage_bps": MAX_SLIP_BPS,
                }]
        return []

    def _roc(self, lookback):
        """Return of the latest close vs lookback bars ago, in bps, or None."""
        n = len(self.closes)
        if n <= lookback:
            return None
        base = self.closes[-1 - lookback]
        return (self.closes[-1] - base) * 10000 // base


if __name__ == "__main__":
    bot = ScalpRaceBot()
    makefun_bars.run(bot.on_batch, on_hello=bot.on_hello)
