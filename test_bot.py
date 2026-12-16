"""Protocol smoke test: feed main.py a synthetic hello/batch/done stream.

Run: python3 test_bot.py
Checks: one reply per batch, orders well-formed, first tradable bar buys
the whole universe (participation floor / cold-start equal weight),
warm-up bars produce no orders, replies are deterministic across runs.
"""

import json
import subprocess
import sys

SYMBOLS = ["FARTCOIN", "JITOSOL", "POPCAT", "RAY", "SOL", "WETH", "WIF"]


def hello(warmup=0):
    return {
        "type": "hello", "protocol": "agent-fun/bars-replay/v1", "seed": "7",
        "warmup_bars": warmup,
        "capital": {"quote": "USDC", "quote_scale": 6, "quote_units": "10000000000"},
        "symbols": [{"symbol": s, "mint": "x", "price_scale": 6, "qty_scale": 6}
                    for s in SYMBOLS],
        "caps": {"max_open_positions": 10, "max_orders_per_bar": 16,
                 "max_weight_bps": 2500, "shorts": False, "leverage": False},
        "fees": {"fee_bps": 10, "slippage_bps": 5, "min_notional_quote_units": "1000000"},
        "bar_interval": "1h", "latency_bars": 1,
    }


def batch(seq, drift=0.001):
    bars = []
    for i, s in enumerate(SYMBOLS):
        price = int(100_000_000 * (1 + drift * seq) * (1 + 0.01 * i))
        bars.append({"symbol": s, "t": seq * 3_600_000, "o": str(price),
                     "h": str(price), "l": str(price), "c": str(price),
                     "v": None, "o_depth": ["1000000000000"],
                     "c_depth": ["1000000000000"]})
    return {"type": "batch", "seq": seq, "t": seq * 3_600_000, "bars": bars,
            "fills": [],
            "account": {"cash_quote_units": "10000000000", "positions": [],
                        "equity_quote_units": "10000000000"}}


def run(warmup=0, n=30, drift=0.001):
    lines = [json.dumps(hello(warmup))]
    lines += [json.dumps(batch(i, drift)) for i in range(n)]
    lines.append(json.dumps({"type": "done", "seq": n, "reason": "end_of_data",
                             "account": {"cash_quote_units": "10000000000",
                                         "positions": [],
                                         "equity_quote_units": "10000000000"}}))
    proc = subprocess.run([sys.executable, "-P", "-s", "main.py"],
                          input="\n".join(lines) + "\n",
                          capture_output=True, text=True, timeout=30)
    assert proc.returncode == 0, proc.stderr
    return [json.loads(line) for line in proc.stdout.splitlines()]


def main():
    replies = run()
    assert len(replies) == 30, len(replies)
    assert all(r["type"] == "reply" and r["seq"] == i for i, r in enumerate(replies))
    first = replies[0]["orders"]
    assert first and all(o["side"] == "buy" for o in first), first
    assert {o["symbol"] for o in first} == set(SYMBOLS), first
    assert all(o["max_slippage_bps"] <= 10_000 for r in replies for o in r["orders"])
    assert all(len(r["orders"]) <= 16 for r in replies)
    warm = run(warmup=5)
    assert all(r["orders"] == [] for r in warm[:5]), warm[:5]
    down = run(drift=-0.002)
    assert down[0]["orders"], "floor buys even into a falling tape"
    assert {o["symbol"] for o in down[0]["orders"]} == set(SYMBOLS)
    assert run() == replies, "non-deterministic replies"
    print("test_bot: OK (30 replies, first-bar universe buys, warm-up silent, deterministic)")


if __name__ == "__main__":
    main()
