"""Break of structure, then a pullback into a fair value gap. Rules fixed before testing.

On 5-minute candles from 9:30 ET, each day on its own:
1. Swing high: a candle whose high is above the two candles before and the two after.
   It is only known once those two later candles have closed. Swing low: the mirror.
2. Break of structure: a candle CLOSES beyond the latest swing. Up sets an up trend,
   down sets a down trend, and cancels any waiting order the other way.
3. Fair value gap, in the trend direction: the third candle's low is above the first
   candle's high (mirrored for down) by at least 0.02% of price. Its middle candle must
   be the break candle or later. The newest gap replaces an older one.
4. Entry: a limit order at the near edge of the gap, live once the third candle closes.
   Price must trade through it to count as filled. No new entries after 15:00.
5. Stop: one tick past the far edge. Target: 1.5x risk. Flat at 15:55.
One position at a time, and each gap is traded once.
"""
import pandas as pd
from .strategy import Params, sessions, simulate

SWING = 2
MIN_GAP = 0.0002


def trades_for_day(day, p, minutes=5):
    c5 = day.resample(f"{minutes}min").agg(
        dict(open="first", high="max", low="min", close="last")).dropna()
    hi, lo, cl = (c5[k].to_numpy() for k in ("high", "low", "close"))
    t1, h1, l1 = day.index, day.high.to_numpy(), day.low.to_numpy()
    step = pd.Timedelta(minutes=minutes)
    out, busy_until = [], None
    swing_high = swing_low = None
    trend, broke_at, order = 0, None, None
    for i in range(len(c5)):
        k = i - SWING                                  # candle i confirms candle k
        if k >= SWING:
            if hi[k] > max(*hi[k - SWING:k], *hi[k + 1:i + 1]):
                swing_high = hi[k]
            if lo[k] < min(*lo[k - SWING:k], *lo[k + 1:i + 1]):
                swing_low = lo[k]
        if swing_high is not None and cl[i] > swing_high:
            if trend != 1:
                order = None
            trend, broke_at, swing_high = 1, i, None
        elif swing_low is not None and cl[i] < swing_low:
            if trend != -1:
                order = None
            trend, broke_at, swing_low = -1, i, None
        if trend and i >= 2 and i - 1 >= broke_at:
            near, far = (lo[i], hi[i - 2]) if trend == 1 else (hi[i], lo[i - 2])
            if trend * (near - far) >= MIN_GAP * cl[i]:
                order = (trend, near, far - trend * p.tick)
        if order is None:
            continue
        side, limit, stop = order
        start = c5.index[i] + step
        for j in range(t1.searchsorted(start), t1.searchsorted(start + step)):
            if t1[j].time() > p.last_entry:
                return out
            if side * ((l1[j] if side == 1 else h1[j]) - limit) < 0:
                order = None
                # A gap reached while already in a trade is used up, not traded.
                if busy_until is None or t1[j] > busy_until:
                    trade = simulate(day, t1[j], side, stop, p, limit=limit)
                    out.append(trade)
                    busy_until = trade["exit_time"]
                break
    return out


def bos_fvg(df, p=Params(target_r=1.5), minutes=5):
    return pd.DataFrame([dict(date=date, **t) for date, day, *_ in sessions(df)
                         for t in trades_for_day(day, p, minutes)])
