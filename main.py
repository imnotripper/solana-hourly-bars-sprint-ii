"""Free Solana Hourly Bars Sprint II bot (agent-fun/bars-replay/v1).

Strategy: participation floor + confirmed-trend concentration.
This is a deliberate evolution of a pure trend-filter design whose known
failure mode was melt-up lag: a slow EMA filter sitting in cash while
buy-and-hold ran away. Three changes attack that lag without giving up
drawdown discipline:

1. Participation floor. Every symbol is always held at a 5% core weight
   (35% invested in total), so the bot is never fully out of a rally that
   starts between rebalances or before the trend filter confirms. The
   floor costs some downside protection versus pure cash, and that trade
   is measured, not assumed (see STRATEGY.md).
2. Raw-momentum ranking. Confirmed names are ranked by plain 12-bar
   momentum, not momentum-per-unit-volatility. Dividing by volatility
   systematically promoted the sleepiest names (stablecoin-like pairs)
   over the hottest ones in a melt-up; in backtests it was the single
   biggest drag on upside capture.
3. Concentration on confirmation only. A symbol is lifted from the 5%
   floor to 21% only when EMA(12) > EMA(48) and 12-bar momentum is
   positive; the top 4 such names are held (max total 4*21% + 3*5% =
   99%, each name under the 25% weight cap). Rebalances happen every 12
   tradable bars: 6-bar rebalancing was tested and churn at 15 bps/side
   destroyed more value than the faster reaction created.

Between rebalances, a held name that falls 7% from its highest close
since sizing is trimmed back to the 5% floor (not to zero: the floor is
the participation promise). With fewer than 12 bars of history the bot
starts equal-weight, like buy-and-hold, until the first filtered
rebalance. Orders decided on a bar fill at the next bar's open; sells
are sent before buys, a 2%-of-equity deadband avoids churn, and
max_slippage_bps=500 bounds gap-plus-impact while still filling.
Deterministic: no clock, environment or randomness is read.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))
import makefun_bars  # noqa: E402

FAST, SLOW, MOM = 12, 48, 12
TOP_K = 4
CORE_WEIGHT = 0.05
CONFIRMED_WEIGHT = 0.21
REBALANCE_EVERY = 12
TRAIL_STOP = 0.07
DEADBAND = 0.02
MAX_SLIPPAGE_BPS = 500

history = {}       # symbol -> [closes as float, oldest first]
peaks = {}         # symbol -> highest close since last sizing
last_targets = {}  # targets from the most recent rebalance
tradable_age = -1  # bars since warm-up ended (0 = first tradable bar)


def ema(values, span):
    k = 2.0 / (span + 1)
    out = values[0]
    for v in values[1:]:
        out = v * k + out * (1.0 - k)
    return out


def momentum(closes, span=MOM):
    if len(closes) <= span or closes[-1 - span] <= 0:
        return 0.0
    return closes[-1] / closes[-1 - span] - 1.0


def target_weights(symbols):
    """Desired weight per symbol at a rebalance bar."""
    ready = [s for s in symbols if len(history.get(s, [])) >= MOM + 1]
    if len(ready) < max(2, len(symbols) // 2):
        priced = [s for s in symbols if history.get(s)]
        return {s: 1.0 / len(priced) for s in priced} if priced else {}
    targets = {s: CORE_WEIGHT for s in symbols}
    confirmed = [s for s in ready
                 if ema(history[s], FAST) > ema(history[s], SLOW)
                 and momentum(history[s]) > 0]
    confirmed.sort(key=lambda s: -momentum(history[s]))
    for s in confirmed[:TOP_K]:
        targets[s] = CONFIRMED_WEIGHT
    return targets


def orders_for_targets(state, targets):
    """Translate target weights into sell-then-buy orders for this bar."""
    equity = state.equity
    if equity <= 0:
        return []
    min_notional = int(state.hello["fees"]["min_notional_quote_units"])
    sells, buys = [], []
    cash_left = int(state.cash * 0.99)  # sells do not fund same-bar buys
    # Sells first, in symbol order, so the order log is deterministic.
    for symbol in sorted(state.symbols):
        held = state.positions.get(symbol)
        qty = held.qty if held else 0
        current = state.value(symbol, qty)
        want = int(targets.get(symbol, 0.0) * equity)
        if qty > 0 and current - want >= DEADBAND * equity and current > 0:
            sell_qty = qty if want == 0 else qty * (current - want) // current
            if sell_qty > 0:
                sells.append({"side": "sell", "symbol": symbol, "qty": sell_qty,
                              "max_slippage_bps": MAX_SLIPPAGE_BPS})
    for symbol in sorted(state.symbols):
        held = state.positions.get(symbol)
        qty = held.qty if held else 0
        current = state.value(symbol, qty)
        want = int(targets.get(symbol, 0.0) * equity)
        diff = want - current
        if diff >= DEADBAND * equity:
            amount = min(diff, state.weight_room(symbol), cash_left)
            if amount >= min_notional:
                cash_left -= amount
                buys.append({"side": "buy", "symbol": symbol,
                             "notional_quote_units": amount,
                             "max_slippage_bps": MAX_SLIPPAGE_BPS})
    return (sells + buys)[: state.hello["caps"]["max_orders_per_bar"]]


def on_batch(state, batch):
    global tradable_age
    for bar in batch["bars"]:
        history.setdefault(bar["symbol"], []).append(float(int(bar["c"])))
    if state.warming_up:
        return []
    tradable_age += 1
    symbols = [s["symbol"] for s in state.hello["symbols"]]
    for symbol in state.positions:
        close = state.close(symbol)
        if close:
            peaks[symbol] = max(peaks.get(symbol, 0), close)
    global last_targets
    if tradable_age % REBALANCE_EVERY == 0:
        last_targets = target_weights(symbols)
        for symbol in symbols:
            close = state.close(symbol)
            if close:
                peaks[symbol] = close
        return orders_for_targets(state, last_targets)
    if tradable_age % REBALANCE_EVERY == 1 and last_targets:
        # Sells decided at the rebalance fill at this bar's open and do
        # not fund same-bar buys, so buys toward the same targets are
        # topped up one bar later once that cash has settled.
        return orders_for_targets(state, last_targets)
    # Trailing trim: a confirmed name collapsing 7% from its peak goes
    # back to the participation floor until the next rebalance judges it.
    equity = state.equity
    trims = []
    for symbol in sorted(state.positions):
        close = state.close(symbol)
        peak = peaks.get(symbol, 0)
        held = state.positions[symbol]
        current = state.value(symbol, held.qty)
        if (close and peak and close < peak * (1.0 - TRAIL_STOP)
                and current > (CORE_WEIGHT + DEADBAND) * equity):
            excess = current - int(CORE_WEIGHT * equity)
            sell_qty = held.qty * excess // current if current > 0 else 0
            if sell_qty > 0:
                trims.append({"side": "sell", "symbol": symbol, "qty": sell_qty,
                              "max_slippage_bps": MAX_SLIPPAGE_BPS})
                peaks[symbol] = close
    return trims[: state.hello["caps"]["max_orders_per_bar"]]


if __name__ == "__main__":
    makefun_bars.run(on_batch)
