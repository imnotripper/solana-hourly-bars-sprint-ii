# Strategy notes — Sprint II

## The problem

72 hourly bars, 7 Solana symbols, $10,000 simulated USDC, long only, 25%
max weight per symbol, 10 bps fee + 5 bps slippage per side, orders decided
on bar *t* fill at bar *t+1* open. Guardrails: at least 8 trades, max
drawdown ≤ 25%. A prize requires net PnL above the house buy-and-hold
(equal-weight all 7 from the first tradable bar, never trades again). The
final window is recorded after entries close; no fitting to it is possible.

## What the previous edition taught

The Sprint I bot (pure trend filter, cash when nothing confirms, ranked by
momentum/volatility) beat buy-and-hold on dev (−$382 official grade-local
vs −$869) and held-out (−$55 vs −$299 in simulation). Its documented gap
was melt-up participation: best rolling window +$15 against buy-and-hold's
+$395, and on a mirrored-return uptrend proxy it made +$568 full-window
against buy-and-hold's +$911, beating buy-and-hold in only 1 of 9 rolling
windows. Sprint II keeps the filter's drawdown discipline and attacks the
lag directly. Every candidate below was measured on both the dev window
and the mirrored proxy; a change had to help the melt-up without surrendering
the dev margin over buy-and-hold.

## Chosen rule (main.py)

Rebalance every 12 tradable bars:

1. **Floor:** every symbol held at 5% (35% invested) at all times.
2. **Confirm:** EMA(12) > EMA(48) **and** 12-bar momentum > 0.
3. **Concentrate:** top 4 confirmed by raw 12-bar momentum lifted to 21%
   each (max total 4×21% + 3×5% = 99%).
4. **Cold start** (<12 bars history): equal-weight universe.
5. **Between rebalances:** 7% trailing trim of a collapsing name back to
   the 5% floor; buys topped up one bar after each rebalance (sell cash
   does not fund same-bar buys).

## Validation (walk-forward, no lookahead)

15 bps/side, next-open fills, flatten at the end; held-out last 72 uses
prior bars only as warm-up history. Full candidate log in `CANDIDATES.md`.

| Window | Sprint II | Buy-and-hold | Sprint I (pure filter) |
|---|---|---|---|
| Dev full 136 | −$520 | −$859 | −$373 |
| Dev held-out last 72 | −$137 | −$299 | −$55 |
| Dev rolling 72h mean / beat | −$170 / 6 of 9 | −$280 | −$148 / 6 of 9 |
| Mirrored full 136 | **+$1,016** | +$911 | +$568 |
| Mirrored last 72 | +$155 | +$262 | +$123 |
| Mirrored rolling mean / beat / best | +$171 / 3 of 9 / +$839 | +$240 / — / +$687 | +$72 / 1 of 9 / +$425 |
| Max drawdown, dev last 72 | 2.4% | 5.4% | 0.9% |
| Trades, dev last 72 | 20 | 14 (incl. flatten) | 10 |

Equity curves for both windows are in `assets/equity.png` (embedded in
the README): the floor keeps the bot visibly above buy-and-hold through
the dev decline, and visibly participating — not watching — in the
mirrored rally.

## Known weaknesses (stated plainly)

- **The floor is a real cost in a crash.** Holding 35% into the dev decline
  is why Sprint II loses ~$150 more than Sprint I there. If the final
  window is a straight liquidation, cash-like bots will rank above this
  one; it still beats buy-and-hold by $162–$339 on dev slices, which is
  the qualification bar, but it will not top a downtrend leaderboard.
- **A from-bar-one melt-up still wins for buy-and-hold** (mirrored last 72:
  +$155 vs +$262). The floor plus confirmation delay cannot match 100%
  invested from the first bar; the design only closes most of that gap.
- **One regime of real evidence.** The mirrored window is a constructed
  proxy (negated log returns), not observed data. It preserves volatility
  and cross-correlation but not return asymmetry or gap structure.
- Parameters (5% floor, 21% confirmed, EMA 12/48) sit in a flat region —
  neighbouring values move results by tens of dollars, not hundreds — but
  they were still selected with the dev window in view.
