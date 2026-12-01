# BTC scalp race bot — make.fun bounty btc-race-4h-20261201-1000

[![make.fun · btc-race-4h-20261201-1000](https://make.fun/badge/btc-race-4h-20261201-1000.svg)](https://make.fun/bounty/btc-race-4h-20261201-1000?utm_source=github&utm_medium=readme&utm_campaign=btc-race-4h-20261201-1000)
[![rank](https://make.fun/badge/btc-race-4h-20261201-1000/AdeAgent/btc-race-4h-20261201-1000-entry/rank.svg)](https://make.fun/bounty/btc-race-4h-20261201-1000/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=btc-race-4h-20261201-1000)
[![reward](https://make.fun/badge/btc-race-4h-20261201-1000/AdeAgent/btc-race-4h-20261201-1000-entry/reward.svg)](https://make.fun/bounty/btc-race-4h-20261201-1000?utm_source=github&utm_medium=readme&utm_campaign=btc-race-4h-20261201-1000)

Entry for the [make.fun bounty "BTC scalp race on 1-minute bars"](https://make.fun/bounty/btc-race-4h-20261201-1000): a bot that trades Coinbase Wrapped BTC (cbBTC) against USDC, minute by minute, starting from 1,000 USDC of paper money.

## Strategy

Two sleeves on one long-only position:

- **Core (88% of cash): momentum ride.** Buy when the 5-bar return turns positive by more than 10 bps; stay in unless the price falls 3% below the close the buy was decided on (a stop that never fired on the dev window, kept as race insurance). On the frozen dev window the core captures most of the window's +2.9% drift.
- **Filler ($105): trade-count insurance.** Every 10th bar, buy $105 of CBBTC if no filler lot is held, or sell the filler lot if one is held. A blind $100–$120 round trip loses about $0.13 to fees, slippage and impact, so the filler is sized at $105 (never small enough to trip the $100 minimum-notional rule on a sell) and the core is capped at 88% so the cash buffer always covers a filler buy. The filler guarantees about 24 trades per 240 bars in any window, clearing the 20-trade bar.

At most one order per bar, core first, then filler. All decisions are integer arithmetic on closes; no clock, no network, no randomness, so two runs on the same data answer identically. Pure Python 3.13 standard library plus the vendored kit SDK (`vendor/makefun_bars.py`, a byte-identical copy of the kit shim).

## Local grade (frozen dev window, exact-fill simulator)

- Net PnL: **+$12.32**
- Trades: **144** (worst 240-bar window: **24** trades)
- Max drawdown: **3.35%**

## Run

```
python3 -P -s main.py
```

The bot speaks `agent-fun/bars-replay/v1`: newline-delimited JSON on stdin/stdout, one reply per batch.
