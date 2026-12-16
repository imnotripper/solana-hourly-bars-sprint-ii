"""Local backtest on the kit's dev window (136 hourly bars, 7 symbols).

Usage: python3 backtest.py <kit-dir>   # kit-dir holds dataset/bars/*.ndjson.gz

Simulator: $10,000 capital, decisions on bar t fill at bar t+1 open,
15 bps cost per side (10 bps fee + 5 bps modelled slippage), 25% weight
cap, 2% deadband, positions flattened at the final close. Windows: full
dev, held-out last 72 bars (prior bars as warm-up history), rolling
72-bar windows every 8 bars, and a mirrored-return copy of the dev
window (every log return negated: same volatility and correlation, but
an uptrend) as a melt-up proxy, since the dev window itself contains no
sustained rally to test upside participation on. This mirrors main.py's
rules; it approximates the house harness, it does not replace
grade-local.
"""

import gzip
import json
import math
import statistics
import sys
from pathlib import Path

COST = 0.0015
CAPITAL = 10_000.0
CORE, CONFIRMED, TOP_K, DEADBAND = 0.05, 0.21, 4, 0.02


def load(kit, mirror=False):
    symbols, opens, closes = [], {}, {}
    for path in sorted(Path(kit, "dataset", "bars").glob("*.ndjson.gz")):
        sym = path.name.split(".")[0]
        rows = [json.loads(line) for line in gzip.open(path, "rt")]
        base = int(rows[0]["o"])
        o = [int(r["o"]) / base for r in rows]
        c = [int(r["c"]) / base for r in rows]
        if mirror:
            mc = [1.0]
            for i in range(1, len(c)):
                mc.append(mc[-1] * math.exp(-math.log(c[i] / c[i - 1])))
            c, o = mc, [1.0] + mc[:-1]
        symbols.append(sym)
        opens[sym], closes[sym] = o, c
    return symbols, opens, closes


def ema(values, span):
    k = 2.0 / (span + 1)
    out = values[0]
    for v in values[1:]:
        out = v * k + out * (1.0 - k)
    return out


class Market:
    def __init__(self, symbols, opens, closes):
        self.symbols, self.opens, self.closes = symbols, opens, closes
        self.n = len(closes[symbols[0]])

    def simulate(self, target_fn, start, end):
        cash, units, trades, pending = CAPITAL, {s: 0.0 for s in self.symbols}, 0, None
        peak, maxdd = CAPITAL, 0.0
        for t in range(start, end):
            if pending is not None:
                eq_open = cash + sum(units[s] * self.opens[s][t] for s in self.symbols)
                for s in self.symbols:  # sells first
                    cur, want = units[s] * self.opens[s][t], pending.get(s, 0) * eq_open
                    if cur - want >= DEADBAND * eq_open:
                        cash += (cur - want) * (1 - COST)
                        units[s] -= (cur - want) / self.opens[s][t]
                        trades += 1
                for s in self.symbols:
                    cur, want = units[s] * self.opens[s][t], pending.get(s, 0) * eq_open
                    if want - cur >= DEADBAND * eq_open and cash > 10:
                        buy = min(want - cur, cash / (1 + COST))
                        cash -= buy * (1 + COST)
                        units[s] += buy / self.opens[s][t]
                        trades += 1
                pending = None
            equity = cash + sum(units[s] * self.closes[s][t] for s in self.symbols)
            peak = max(peak, equity)
            maxdd = max(maxdd, 1 - equity / peak)
            if t < end - 1:
                weights = {s: units[s] * self.closes[s][t] / equity for s in self.symbols}
                pending = target_fn(t, weights, t - start)
        held = sum(units[s] * self.closes[s][end - 1] for s in self.symbols)
        trades += sum(1 for s in self.symbols if units[s] > 0)
        return cash + held * (1 - COST) - CAPITAL, trades, maxdd


def buy_and_hold(mkt):
    def fn(t, w, age):
        return {s: 1 / len(mkt.symbols) for s in mkt.symbols} if age < 2 else w
    return fn


def sprint_ii(mkt):
    """main.py: 5% floor everywhere, top-4 confirmed (EMA12>48, mom12>0,
    ranked by raw mom12) lifted to 21%, rebalance every 12 bars."""
    def fn(t, w, age):
        if sum(w.values()) > 0.05 and age % 12 != 0:
            return w
        if t < 12:
            return {s: 1 / len(mkt.symbols) for s in mkt.symbols}
        targets = {s: CORE for s in mkt.symbols}
        confirmed = []
        for s in mkt.symbols:
            hist = mkt.closes[s][: t + 1]
            mom = hist[-1] / hist[-13] - 1
            if ema(hist, 12) > ema(hist, 48) and mom > 0:
                confirmed.append((mom, s))
        for _, s in sorted(confirmed, reverse=True)[:TOP_K]:
            targets[s] = CONFIRMED
        return targets
    return fn


def report(label, mkt):
    windows = [("full dev (136 bars)", 0, mkt.n),
               ("held-out last 72 bars", mkt.n - 72, mkt.n)]
    bh_rolls = [mkt.simulate(buy_and_hold(mkt), s, s + 72)[0]
                for s in range(0, mkt.n - 71, 8)]
    print(f"\n== {label}")
    for name, fn in [("buy-and-hold", buy_and_hold(mkt)), ("sprint-ii (main.py)", sprint_ii(mkt))]:
        rolls = []
        print(name)
        for win_label, a, b in windows:
            pnl, trades, dd = mkt.simulate(fn, a, b)
            print(f"  {win_label:24} net PnL ${pnl:9.2f}  trades {trades:3d}  maxDD {dd*100:.1f}%")
        rolls = [mkt.simulate(fn, s, s + 72)[0] for s in range(0, mkt.n - 71, 8)]
        beat = sum(1 for a, b in zip(rolls, bh_rolls) if a > b)
        margin = statistics.mean(a - b for a, b in zip(rolls, bh_rolls))
        print(f"  rolling margin vs buy-and-hold: mean ${margin:+.2f} per 72h window")
        print(f"  rolling 72h x{len(rolls)}: mean ${statistics.mean(rolls):.2f} "
              f"median ${statistics.median(rolls):.2f} min ${min(rolls):.2f} "
              f"max ${max(rolls):.2f} beat-B&H {beat}/{len(rolls)}")


def main():
    kit = sys.argv[1] if len(sys.argv) > 1 else "."
    report("dev window (downtrend)", Market(*load(kit)))
    report("mirrored returns (melt-up proxy)", Market(*load(kit, mirror=True)))


if __name__ == "__main__":
    main()
