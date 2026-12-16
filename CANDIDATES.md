# Candidate search log — Sprint II

All figures: local simulator, $10,000, 15 bps/side, next-open fills.
"Dev" = kit's 136-bar falling window (buy-and-hold −$859 full / −$299
last-72 / rolling mean −$280). "Mirror" = same window with every log
return negated, a melt-up proxy (buy-and-hold +$911 / +$262 / +$240).
A candidate had to improve the mirror without surrendering the dev
margin over buy-and-hold; single-slice wins were treated as noise.
Differences under ~$50 on one slice are not evidence at this sample size.

## Families tried

| Family | Dev full | Dev last72 | Mirror full | Mirror last72 | Verdict |
|---|---|---|---|---|---|
| Sprint I pure filter (mom/vol rank) | −$373 | −$55 | +$568 | +$123 | baseline; melt-up lag |
| Two-speed ignition (EMA6/24, 12–18%, R6) | −$677…−$833 | −$180…−$195 | +$13…+$351 | −$6…+$22 | rejected: whipsaw + churn |
| Breadth thrust (≥5/7 up, median mom6>0.5–1%) | −$569…−$668 | −$113…−$197 | −$83…+$14 | −$43…−$23 | rejected: fires on bounces |
| Breakout ignition (24h high) | −$615 | −$176 | +$13 | −$6 | rejected |
| Rebalance every 6 (pure filter) | −$398 | −$165 | −$131 | −$6 | rejected: churn kills mirror |
| Add-on-strength at R6 (buys only) | −$595 | −$162 | +$888 | +$184 | rejected: worse than R12 |
| Exit hysteresis (hold until mom12<−1%) | −$619 | −$287 | +$619 | +$235 | rejected: holds dev losers |
| Faster confirm EMA8/32 + floor | −$641 | −$187 | +$653 | +$194 | rejected |
| **Participation floor + raw-mom rank** | **−$520** | **−$137** | **+$1,016** | **+$155** | **chosen** |

## Floor / concentration sensitivity (raw-momentum rank, R12)

| Variant | Dev full | Dev last72 | Mirror full | Mirror last72 | Mirror beat |
|---|---|---|---|---|---|
| Floor 4%, confirmed 22% | −$485 | −$120 | +$1,021 | +$143 | 3/9 |
| **Floor 5%, confirmed 21% (chosen)** | **−$520** | **−$137** | **+$1,016** | **+$155** | **3/9** |
| Floor 6%, confirmed 20% | −$556 | −$154 | +$996 | +$166 | 2/9 |
| Floor 7%, confirmed 21% (scaled) | −$605 | −$181 | +$986 | +$197 | 4/9 |
| Floor 6%, top-5 @17% | −$549 | −$148 | +$930 | +$154 | 2/9 |
| Floor 6%, mom/vol rank (Sprint I rank) | −$567 | −$162 | +$690 | +$194 | 3/9 |

The chosen point is the middle of the floor ladder, not the argmax on any
slice: floor 4% wins dev, floor 7% wins the mirror last-72, and 5% keeps
most of both. The ranking change is the clearest effect in the whole
search — raw momentum versus momentum/volatility is worth roughly +$300
on the mirrored full window at the same floor.

## Rejected ideas

- **Faster everything** (EMA6/24 ignition, R6 rebalance, EMA8/32 confirm):
  every variant paid more in whipsaw and fees than it recovered in earlier
  entry, on both windows. The lag is not fixed by reacting faster; it is
  fixed by never being fully out (the floor).
- **Thrust/breakout triggers:** in a falling tape they fire on dead-cat
  bounces; in the mirror the confirmed set is already full when they fire.
- **Pure cash / near-cash:** best dev PnL, fails the 8-trade guardrail and
  cannot qualify in an uptrend — the exact failure Sprint II exists to fix.
- **Shorting / leverage:** not available (`shorts: false`,
  `leverage: false`); the floor is long-only by construction.
