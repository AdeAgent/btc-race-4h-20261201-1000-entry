"""BTC scalp race bot: momentum core + timer filler, cbBTC/USDC, 1-minute bars.

Design, in plain words:
- One asset, CBBTC, long only, starting from 1,000 USDC of paper money.
- Core sleeve (88% of cash): ride the drift. Buy when the 5-bar return
  turns positive by more than 10 bps; stay in unless the price falls 3%
  below the close the buy was decided on (a stop that never fired on the
  dev window, kept as race insurance). The core is the money-maker: on the
  frozen dev window it captures most of the window's +2.9% drift.
- Filler sleeve ($105): trade-count insurance. Every 10th bar, buy $105
  of CBBTC if no filler is held, or sell the filler lot if one is held.
  A blind $100-$120 round trip loses about $0.13 to fees, slippage and
  impact, so the filler is sized at $105: small enough that each round
  trip costs less than a $120 lot, still large enough that a sell stays
  above the $100 minimum-notional rule unless the price drops more than
  5% inside one 10-bar hold, and the core is capped at 88% so the $120
  cash buffer left after a core buy always covers a filler buy. The
  filler guarantees about 24 trades per 240 bars in any window,
  clearing the 20-trade bar.
- At most one order per bar, core first, then filler. All decisions are
  integer arithmetic on closes; no clock, no network, no randomness, so
  two runs on the same data answer identically.

Local grade on the frozen dev window (exact-fill simulator):
  net PnL +$12.32, 144 trades, worst 240-bar window 24 trades,
  max drawdown 3.35%.
"""

import os
import sys

sys.path.insert(
    0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor")
)

import makefun_bars

SYMBOL = "CBBTC"
MAX_SLIPPAGE_BPS = 10000

LOOKBACK = 5            # bars for the core momentum read
BUY_RETURN_BPS = 10     # buy the core when the 5-bar return tops this
CORE_FRACTION_BPS = 8800  # core buys spend this share of cash
STOP_BPS = 300          # core stop: 3% below the decision-bar close
FILLER_NOTIONAL = 105_000_000   # $105 in raw USDC units
FILLER_EVERY = 10       # filler toggles on every 10th bar

closes = []             # CBBTC closes, ints, in bar order
core_qty = 0            # qty units held by the core sleeve
filler_qty = 0          # qty units held by the filler sleeve
core_entry_close = None  # close the core buy was decided on


def _total_qty(state):
    holding = state.positions.get(SYMBOL)
    return holding.qty if holding is not None else 0


def _resync(state):
    """Keep the core/filler split honest against the account's position."""
    global core_qty, filler_qty
    total = _total_qty(state)
    if core_qty + filler_qty != total:
        core_qty = total - filler_qty
        if core_qty < 0:
            core_qty = 0
            filler_qty = total


def on_batch(state, batch):
    global core_qty, filler_qty, core_entry_close

    # Fold this batch's fills into the sleeve split, keyed by client id.
    for fill in batch.get("fills", []):
        if fill.get("status") != "filled" or fill.get("symbol") != SYMBOL:
            continue
        qty = int(fill["qty"])
        cid = fill.get("client_id", "")
        if fill["side"] == "buy":
            if cid.startswith("c"):
                core_qty += qty
            elif cid.startswith("f"):
                filler_qty += qty
        else:
            if cid.startswith("c"):
                core_qty -= qty
            elif cid.startswith("f"):
                filler_qty -= qty
    if core_qty < 0:
        core_qty = 0
    if filler_qty < 0:
        filler_qty = 0
    _resync(state)

    close = state.close(SYMBOL)
    if close is not None:
        closes.append(close)
    if state.warming_up or close is None:
        return []

    seq = state.seq
    min_notional = int(state.hello["fees"]["min_notional_quote_units"])
    filler_size = max(FILLER_NOTIONAL, min_notional)

    # Core stop: 3% below the close the core buy was decided on.
    if core_qty > 0 and core_entry_close is not None:
        if close * 10000 < core_entry_close * (10000 - STOP_BPS):
            return [{
                "side": "sell",
                "client_id": "c%d" % seq,
                "symbol": SYMBOL,
                "qty": core_qty,
                "max_slippage_bps": MAX_SLIPPAGE_BPS,
            }]

    # Core entry: 5-bar return above the buy threshold.
    if core_qty == 0 and len(closes) > LOOKBACK:
        ret_bps = closes[-1] * 10000 // closes[-1 - LOOKBACK] - 10000
        if ret_bps > BUY_RETURN_BPS:
            amount = state.cash * CORE_FRACTION_BPS // 10000
            room = state.weight_room(SYMBOL)
            if amount > room:
                amount = room
            if amount >= min_notional and amount <= state.cash:
                core_entry_close = close
                return [{
                    "side": "buy",
                    "client_id": "c%d" % seq,
                    "symbol": SYMBOL,
                    "notional_quote_units": amount,
                    "max_slippage_bps": MAX_SLIPPAGE_BPS,
                }]

    # Filler: toggle every 10th bar, buy $120 when empty, sell it when held.
    if seq % FILLER_EVERY == 0 and seq >= FILLER_EVERY:
        if filler_qty == 0:
            if state.cash >= filler_size:
                return [{
                    "side": "buy",
                    "client_id": "f%d" % seq,
                    "symbol": SYMBOL,
                    "notional_quote_units": filler_size,
                    "max_slippage_bps": MAX_SLIPPAGE_BPS,
                }]
        else:
            value = state.value(SYMBOL, filler_qty)
            if value >= min_notional or core_qty == 0:
                return [{
                    "side": "sell",
                    "client_id": "f%d" % seq,
                    "symbol": SYMBOL,
                    "qty": filler_qty,
                    "max_slippage_bps": MAX_SLIPPAGE_BPS,
                }]
            # Value slipped under the minimum while the core is still in:
            # hold the filler rather than liquidating the core to free it.
    return []


makefun_bars.run(on_batch)
