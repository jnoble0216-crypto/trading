"""15-minute opening range breakout with retest and confirmation.

1. Mark the high and low of 9:30-9:45 ET.
2. On 5-minute candles, wait for a CLOSE beyond a line (the break).
3. A later candle must touch that line again (the retest).
4. The retest candle, or any later one, must close back beyond the line in the
   breakout direction and be green for a buy / red for a sell (the confirmation).
5. Enter at the open of the next bar.
6. Stop: the other side of the range ("range"), or just past the furthest price
   reached since the retest began ("retest").
7. Target: a multiple of the risk, or None to hold until the flat time.
"""
from dataclasses import dataclass
import datetime as dt
import pandas as pd


@dataclass(frozen=True)
class Params:
    stop: str = "range"            # "range" or "retest"
    target_r: float | None = 1.5   # None = no target, exit at flat time
    tick: float = 0.25
    retest_ticks: int = 0          # how close to the line counts as a touch
    last_entry: dt.time = dt.time(15, 0)
    flat: dt.time = dt.time(15, 55)
    slip_ticks: int = 1            # per market or stop fill


def find_signal(five, hi, lo, p):
    """`five`: 5-minute bars from 9:45 on. Returns (entry_time, side, stop) or None."""
    side, touched, extreme = 0, False, None
    tol = p.retest_ticks * p.tick
    for t, o, h, l, c in zip(five.index, five.open, five.high, five.low, five.close):
        broke = 1 if c > hi else -1 if c < lo else 0
        if broke and broke != side:          # first break, or flipped to the other side
            side, touched, extreme = broke, False, None
            continue
        if not side:
            continue
        line = hi if side == 1 else lo
        if (l <= line + tol) if side == 1 else (h >= line - tol):
            touched = True
        if not touched:
            continue
        far = l if side == 1 else h
        extreme = far if extreme is None else (min if side == 1 else max)(extreme, far)
        if side * (c - line) > 0 and side * (c - o) > 0:
            entry = t + pd.Timedelta(minutes=5)
            if entry.time() > p.last_entry:
                return None
            if p.stop == "range":
                stop = lo if side == 1 else hi
            else:
                stop = extreme - side * p.tick
            return entry, side, stop
    return None


def simulate(day, entry_time, side, stop, p, limit=None):
    """Walk the bars from entry. If one bar hits both stop and target, count the stop.

    Enters at the open plus slippage, or at `limit` when a resting order is filled inside
    the first bar. That bar can then hit the stop, but not the target, because the order
    of prices inside it is unknown.
    """
    bars = day[(day.index >= entry_time) & (day.index.time < p.flat)]
    if bars.empty:
        return None
    slip = p.slip_ticks * p.tick
    entry = bars.open.iloc[0] + side * slip if limit is None else limit
    risk = side * (entry - stop)
    if risk <= 0:
        return None
    target = None if p.target_r is None else (
        entry + side * round(p.target_r * risk / p.tick) * p.tick)
    worst = 0.0
    for t, o, h, l in zip(bars.index, bars.open, bars.high, bars.low):
        adverse = l if side == 1 else h
        if side * (adverse - stop) <= 0:
            # A gap through the stop fills at the open, not at the stop price.
            fill = (min if side == 1 else max)(o, stop) - side * slip
            reason = "stop"
            break
        worst = min(worst, side * (adverse - entry))
        # The target is a limit order: price must trade THROUGH it to count.
        if target is not None and (limit is None or t > entry_time) and side * ((h if side == 1 else l) - target) > 0:
            fill, reason = target, "target"
            break
    else:
        t, reason = bars.index[-1], "time"
        fill = bars.close.iloc[-1] - side * slip
    points = side * (fill - entry)
    return dict(entry_time=bars.index[0], exit_time=t, side=side, entry=entry, stop=stop,
                exit=fill, reason=reason, risk=risk, points=points, worst=min(worst, points))


def sessions(df):
    """Yield (date, day bars, 5-min bars after the range, high, low) for full days only."""
    step = int(df.index.to_series().diff().mode()[0].total_seconds() // 60)
    if step not in (1, 5):
        raise ValueError(f"need 1- or 5-minute bars, got {step}")
    rth = df.between_time("09:30", "15:59")
    for date, day in rth.groupby(rth.index.date):
        opening = day.between_time("09:30", "09:44")
        # Skip half days and days with holes in the opening range.
        if len(opening) < 15 // step or day.index[-1].time() < dt.time(15, 50):
            continue
        rest = day.between_time("09:45", "15:59")
        five = rest.resample("5min").agg(
            dict(open="first", high="max", low="min", close="last")).dropna()
        yield date, day, five, opening.high.max(), opening.low.min()


def run(df, p=Params()):
    """At most one trade a day. Returns a trade table in points for one contract."""
    out = []
    for date, day, five, hi, lo in sessions(df):
        sig = find_signal(five, hi, lo, p)
        trade = sig and simulate(day, *sig, p)
        if trade:
            out.append(dict(date=date, high=hi, low=lo, **trade))
    return pd.DataFrame(out)
