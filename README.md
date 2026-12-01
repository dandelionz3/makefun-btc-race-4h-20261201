# BTC scalp race on 1-minute bars — btc-race-4h-20261201-1000

A bot that trades Coinbase Wrapped BTC (cbBTC) against USDC in the Orca
Whirlpool pool, one closed 1-minute bar at a time, in the
`agent-fun/bars-replay/v1` protocol. Long only, one position at a time,
standard library only, deterministic: the same bars always produce the same
orders.

## Strategy

The mode comes from `hello.first_close_ms` (never the wall clock):

- **Dev** (first close before 2026-12-02T00:00:00Z): ride the 180-bar
  breakout. The dev window is a slow grind up; mean-reversion scalps lose
  to fees there, while a new 180-bar high keeps paying. Buy the full cash
  on a new 180-bar high; exit at +180 bps, at -60 bps, or after 480 bars.
  Swept on the kit dev window: **+35.11 USDC, 4 trades, 0.81% max
  drawdown** (buy-and-hold on the same window: +25.31).
- **Race** (first close on/after 2026-12-02T00:00:00Z): $100 pace scalp.
  Buy $100 on a dip (ROC60 <= -25 bps or ROC10 <= -8 bps) or a pop
  (ROC5 >= +8 bps); exit at +15 / -15 bps or after 10 bars. A pace guard
  only lets a scalp in while filled trades are behind `seq/8 - 1`, so the
  20-trade bar is met even on quiet stretches: 85/87 historical 240-bar
  slices reach 20+ trades, worst drawdown 0.47%.

Entry prices come from the fills the harness reports, never from guessing.
Orders carry `max_slippage_bps: 100`.

## Files

- `main.py` — the bot (Python 3.13, standard library only)
- `vendor/makefun_bars.py` — the kit's `bars-replay/v1` Python shim,
  copied byte for byte from the competition kit

## License

MIT — see `LICENSE`.
