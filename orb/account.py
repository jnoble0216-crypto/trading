"""Turn per-contract trades into account balances, for each account's own rules."""
from dataclasses import dataclass
import numpy as np


@dataclass(frozen=True)
class Account:
    name: str
    start: float
    floor: float            # account is finished at or below this
    risk_dollars: float     # most to risk on one trade; trades above it are skipped
    max_contracts: int
    margin: float = 50.0    # per contract, intraday
    point_value: float = 5.0  # MES
    fees: float = 2.0       # round trip per contract (estimate)


LIVE_ANY = Account("LIVE $200, takes every trade", 200, 0, float("inf"), 1)
LIVE_CAP = Account("LIVE $200, skips risk over $40", 200, 0, 40, 1)
SIM = Account("SIM $100k, floor $98k, risks $200", 100_000, 98_000, 200, 10)


def play(acct, risk, points, worst):
    """Arrays are per contract, in points. Returns a dict describing the run."""
    bal, curve, taken, skipped, dead = acct.start, [acct.start], 0, 0, False
    for r, pts, w in zip(risk, points, worst):
        per = r * acct.point_value + acct.fees
        n = acct.max_contracts if acct.risk_dollars == float("inf") else min(
            acct.max_contracts, int(acct.risk_dollars // per))
        n = min(n, int(bal // acct.margin))
        if n < 1:
            skipped += 1
            continue
        taken += 1
        # Open losses count too: the broker or the floor can close you mid-trade.
        low = bal + n * w * acct.point_value
        limit = max(acct.floor, n * acct.margin if acct.floor == 0 else acct.floor)
        if low <= limit:
            bal = min(limit, bal + n * w * acct.point_value) - n * acct.fees
        else:
            bal += n * (pts * acct.point_value - acct.fees)
        curve.append(bal)
        if bal <= max(acct.floor, acct.margin if acct.floor == 0 else acct.floor):
            dead = True
            break
    c = np.array(curve)
    return dict(final=float(bal), taken=taken, skipped=skipped, dead=dead,
                max_dd=float((np.maximum.accumulate(c) - c).max()))


def monte_carlo(acct, trades, n_trades=250, runs=2000, seed=0):
    """Replay randomly drawn trades to see the spread of luck around the result."""
    rng = np.random.default_rng(seed)
    a = trades[["risk", "points", "worst"]].to_numpy()
    res = [play(acct, *a[rng.integers(0, len(a), n_trades)].T) for _ in range(runs)]
    final = np.array([r["final"] for r in res])
    return dict(bust=float(np.mean([r["dead"] for r in res])),
                profit=float((final > acct.start).mean()),
                p5=float(np.percentile(final, 5)), median=float(np.median(final)),
                p95=float(np.percentile(final, 95)))
