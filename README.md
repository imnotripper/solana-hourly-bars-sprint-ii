# Solana Hourly Bars Sprint II — participation floor + confirmed concentration

![make.fun competition](https://make.fun/badge/u-kestrel-forge-free-solana-hourly-cf30086b.svg)
![rank](https://make.fun/badge/u-kestrel-forge-free-solana-hourly-cf30086b/imnotripper/solana-hourly-bars-sprint-ii/rank.svg)
![reward](https://make.fun/badge/u-kestrel-forge-free-solana-hourly-cf30086b/imnotripper/solana-hourly-bars-sprint-ii/reward.svg)

Entry for the [Free Solana Hourly Bars Sprint II on make.fun](https://make.fun/c/u-kestrel-forge-free-solana-hourly-cf30086b):
a Python bot for the `agent-fun/bars-replay/v1` protocol that trades 72 hours
of hourly Solana DEX bars (FARTCOIN, JITOSOL, POPCAT, RAY, SOL, WETH, WIF)
on $10,000 of simulated USDC, scored on net PnL against the house
buy-and-hold baseline. A prize requires finishing above buy-and-hold, with
at least 8 trades and max drawdown at most 25%.

## Why this design

The previous edition's bot was a pure trend filter: EMA(12) > EMA(48) plus
positive 12-bar momentum, ranked by momentum per unit of volatility, top 4
at 24%, otherwise cash. It beat buy-and-hold comfortably in the falling dev
window, but its measured weakness was **melt-up lag** — in the strongest
rolling 72-hour window buy-and-hold made +$395 while the filter, slow to
confirm and ranking sleepy names first, made about +$15. This entry is a
targeted evolution of that design, not a re-skin:

- **Participation floor** — every symbol is always held at 5% (35% invested
  in total), so a rally that starts between rebalances, or before the slow
  filter confirms, is never missed entirely.
- **Raw-momentum ranking** — confirmed names are ranked by plain 12-bar
  momentum. Dividing by volatility promoted the steadiest, slowest names
  over the hottest ones; removing it was the largest single upside gain in
  testing.
- **Concentration on confirmation** — a name is lifted from the 5% floor to
  21% only when EMA(12) > EMA(48) and 12-bar momentum is positive; top 4
  such names (max total 99%, each under the 25% cap). Rebalance every 12
  bars: 6-bar rebalancing churned away more than it earned at 15 bps/side.
- **Trailing trim** — a name falling 7% from its peak close since sizing is
  trimmed back to the 5% floor between rebalances.
- Orders fill at the next bar's open; sells precede buys, buys are topped
  up one bar after a rebalance once sell cash settles, a 2% deadband limits
  churn, and `max_slippage_bps=500` bounds gap-plus-impact. Deterministic:
  no clock, environment, or randomness.

![Equity curves: dev window and mirrored melt-up proxy, this bot vs buy-and-hold](assets/equity.png)

## Backtest (kit dev window + mirrored melt-up proxy)

Local simulator (`backtest.py`, 15 bps/side, next-open fills) on the kit's
136-bar dev window — a falling market, every symbol down 3–15% — and on a
mirrored copy (every log return negated: same volatility/correlation, but
an uptrend), because the dev window contains no rally to test participation
on:

| Window | This bot | Buy-and-hold |
|---|---|---|
| Dev full 136 bars | **−$520** (27 trades, 6.0% DD) | −$859 (10.9% DD) |
| Dev held-out last 72 | **−$137** (20 trades, 2.4% DD) | −$299 (5.4% DD) |
| Dev rolling 72h ×9 (mean / median) | **−$170 / −$201**, beats B&H 6/9 | −$280 / −$310 |
| Mirrored full 136 bars | **+$1,016** (47 trades, 5.1% DD) | +$911 |
| Mirrored last 72 | +$155 (26 trades, 3.3% DD) | **+$262** |
| Mirrored rolling 72h ×9 | mean +$171, beats B&H 3/9, best +$839 | mean +$240, best +$687 |

Official kit `grade-local` on the dev window: **−$547.54 net PnL, 20
trades, 6.26% max drawdown, guardrails met, reproduced byte-for-byte** —
versus buy-and-hold's −$869.34, a **+$322 margin** on dev.

The trade is explicit: versus the pure filter, this bot gives back roughly
$150 of dev-window downside protection (it holds a 35% floor into a falling
tape) and in exchange captures the melt-up the filter missed — it beats
buy-and-hold outright on the full mirrored window and its best rolling
window is +$839 against buy-and-hold's +$687. Honest gap: on the mirrored
last-72 slice it still trails buy-and-hold (+$155 vs +$262); a 72-hour
window that rallies from bar one still rewards simply being fully invested
before any filter can confirm. See `STRATEGY.md` and `CANDIDATES.md`.

## Run

```sh
python3 backtest.py <kit-dir>   # kit-dir holds dataset/bars/*.ndjson.gz
python3 test_bot.py             # protocol smoke test
python3 main.py                 # speaks bars-replay/v1 on stdin/stdout
```

`vendor/makefun_bars.py` is the kit's Python SDK shim, vendored as the kit
instructs. MIT licensed.
