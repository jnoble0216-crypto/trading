"""Liquidity sweep, 5-minute shift, 5-minute gap, 1-minute trigger. Rules fixed before testing.

1. Key levels: yesterday's 9:30-16:00 high and low, and the overnight (18:00-9:30) high
   and low. After 9:30, trading above a high looks for a SELL, below a low for a BUY.
   Each level counts once a day, and not at all if the 9:30 open is already beyond it. A sweep of the other side starts the search over.
2. 5-minute shift in that direction: a close beyond the latest swing (break of structure),
   or a close through the far side of the latest opposite fair value gap (inverse gap).
3. A 5-minute fair value gap in that direction, whose middle candle is the shift candle or
   later. A close through its far side cancels it; a newer gap replaces it.
4. Price pulls back into that gap (assumed; `pullback=False` skips this).
5. 1-minute break of structure or inverse gap in that direction: enter at the next open.
6. Stop: one tick past the latest 1-minute swing. Target 1.5x risk. No entry after 15:00,
   flat at 15:55. One trade per sweep, one position at a time.
A swing high is above the two candles before it and not below the two after (mirrored
for lows). Structure is tracked from 04:00 ET.
"""
import datetime as dt
import pandas as pd
from .strategy import Params, sessions, simulate


class Structure:
    """Follows closed candles on one timeframe."""

    def __init__(self, min_gap):
        self.min_gap = min_gap
        self.bars = []                      # last five (high, low)
        self.swing = {1: None, -1: None}    # latest swing high / low, for stops
        self.unbroken = dict(self.swing)    # the same, cleared once broken
        self.gap = {1: None, -1: None}      # far edge of the latest up / down gap

    def close(self, h, l, c):
        """Returns (sides that shifted, new gap as (side, near, far) or None)."""
        b = self.bars = (self.bars + [(h, l)])[-5:]
        if len(b) == 5:
            if b[2][0] > max(b[0][0], b[1][0]) and b[2][0] >= max(b[3][0], b[4][0]):
                self.swing[1] = self.unbroken[1] = b[2][0]
            if b[2][1] < min(b[0][1], b[1][1]) and b[2][1] <= min(b[3][1], b[4][1]):
                self.swing[-1] = self.unbroken[-1] = b[2][1]
        shifts = set()
        for side in (1, -1):
            level = self.unbroken[side]
            if level is not None and side * (c - level) > 0:
                shifts.add(side)
                self.unbroken[side] = None
            far = self.gap[-side]
            if far is not None and side * (c - far) > 0:
                shifts.add(side)
                self.gap[-side] = None
        new = None
        if len(b) >= 3:
            for side, near, far in ((1, l, b[-3][0]), (-1, h, b[-3][1])):
                if side * (near - far) >= self.min_gap * c:
                    new = (side, near, far)
                    self.gap[side] = far
        return shifts, new


def trades_for_day(bars, start, levels, p, pullback=True, log=None):
    """`bars`: 1-minute bars from 04:00. `levels`: [(side to trade, price, live from, last
    minute it counts)]. The two times are optional. If `log` is a list, each setup adds a dict to it with the
    time it reached each step.
    """
    t = bars.index
    o, h, l, c = (bars[k].to_numpy() for k in ("open", "high", "low", "close"))
    bucket = t.floor("5min")
    one, five = Structure(0.0001), Structure(0.0002)
    first = o[t.searchsorted(start)]
    levels = [lv if len(lv) == 4 else (*lv, start, bars.index[-1]) for lv in levels]
    levels, out = [lv for lv in levels if lv[2] > start or lv[0] * (first - lv[1]) >= 0], []
    seen = {}
    side, shift_age, gap, touched, busy = 0, None, None, False, None
    h5 = l5 = None
    for j in range(len(bars) - 1):
        h5 = h[j] if h5 is None else max(h5, h[j])
        l5 = l[j] if l5 is None else min(l5, l[j])
        free = t[j] >= start and (busy is None or t[j] > busy)
        if t[j] >= start:
            for lv in list(levels):
                if lv[2] <= t[j] <= lv[3] and lv[0] * ((l[j] if lv[0] == 1 else h[j]) - lv[1]) < 0:
                    levels.remove(lv)
                    if free and lv[0] != side:
                        side, shift_age, gap, touched = lv[0], None, None, False
                        seen = dict(sweep=t[j], side=side, level=lv[1])
                        if log is not None:
                            log.append(seen)
        if gap and side * ((l[j] if side == 1 else h[j]) - gap[0]) <= 0:
            touched = True
            seen.setdefault("pullback", t[j])
        shifts, _ = one.close(h[j], l[j], c[j])
        if free and gap and (touched or not pullback) and side in shifts:
            if t[j + 1].time() > p.last_entry:
                return out
            swing = one.swing[-side]
            stop = None if swing is None else swing - side * p.tick
            if stop is not None and side * (o[j + 1] - stop) > 0:
                trade = simulate(bars, t[j + 1], side, stop, p)
                if trade:
                    out.append(trade)
                    seen.update(entry=t[j + 1], reason=trade["reason"], points=trade["points"])
                    busy = trade["exit_time"]
                    side, shift_age, gap, touched = 0, None, None, False
        if bucket[j + 1] != bucket[j]:                 # a 5-minute candle just closed
            shifts, new = five.close(h5, l5, c[j])
            h5 = l5 = None
            if side:
                if shift_age is not None:
                    shift_age += 1
                elif side in shifts:
                    shift_age = 0
                    seen["shift"] = t[j]
                if gap and side * (c[j] - gap[1]) < 0:
                    gap, touched = None, False
                # The middle candle of a gap is one candle old when the gap completes.
                if new and new[0] == side and shift_age is not None and shift_age >= 1:
                    gap, touched = new[1:], False
                    seen.setdefault("gap", t[j])
    return out


def liquidity(df, p=Params(target_r=1.5), pullback=True):
    out, prev = [], None
    for date, day, *_ in sessions(df):
        if prev and (date - prev[0]).days <= 5:
            nine30 = day.index[0].normalize() + pd.Timedelta(hours=9, minutes=30)
            i = df.index.searchsorted(nine30 - pd.Timedelta(hours=15, minutes=30))
            k = df.index.searchsorted(nine30)
            night = df.iloc[i:k]
            if len(night) > 300:
                levels = [(-1, prev[1]), (1, prev[2]), (-1, night.high.max()), (1, night.low.min())]
                early = night[night.index.time >= dt.time(4, 0)]
                early = early[early.index.date == date]
                bars = pd.concat([early, day])
                out += [dict(date=date, **t)
                        for t in trades_for_day(bars, nine30, levels, p, pullback)]
        prev = (date, day.high.max(), day.low.min())
    return pd.DataFrame(out)


def swing_levels_4h(df):
    """4-hour swing highs and lows as (side, price, live from, dead from).

    Candles start at 18:00, 22:00, 02:00 ... ET. A swing needs two candles on each side,
    so it goes live when the second one after it closes. It dies when price first trades
    through it, or after 7 days.
    """
    wall = df.set_axis(df.index.tz_localize(None))         # clock time, so DST cannot shift candles
    c = wall.resample("4h", offset="2h").agg(dict(high="max", low="min")).dropna()
    h, l, t = c.high.to_numpy(), c.low.to_numpy(), c.index
    H, L, T = df.high.to_numpy(), df.low.to_numpy(), wall.index
    out = []
    for i in range(2, len(c) - 2):
        live = t[i + 2] + pd.Timedelta(hours=4)
        a, b = T.searchsorted(t[i] + pd.Timedelta(hours=4)), T.searchsorted(live)
        z = T.searchsorted(t[i] + pd.Timedelta(days=7))
        for side, x, hit in ((-1, h, lambda k: H[a:z] > k), (1, l, lambda k: L[a:z] < k)):
            y = -side * x
            if y[i] > max(y[i - 2:i]) and y[i] >= max(y[i + 1:i + 3]):
                through = hit(x[i])
                dead = T[a + through.argmax()] if through.any() else t[i] + pd.Timedelta(days=7)
                if dead >= live:
                    out.append((side, x[i], live, dead))
    return out


def last_candle_levels_4h(df):
    """High and low of the last finished 4-hour candle, in the same form.

    Each pair goes live when its candle closes, and dies when price first trades through
    it or when the next candle closes, whichever is sooner.
    """
    wall = df.set_axis(df.index.tz_localize(None))
    c = wall.resample("4h", offset="2h").agg(dict(high="max", low="min")).dropna()
    H, L, T = df.high.to_numpy(), df.low.to_numpy(), wall.index
    four, out = pd.Timedelta(hours=4), []
    for i in range(len(c)):
        live = c.index[i] + four
        end = c.index[i + 1] + four if i + 1 < len(c) else live + four
        a, z = T.searchsorted(live), T.searchsorted(end)
        for side, x, through in ((-1, c.high.iloc[i], H[a:z] > c.high.iloc[i]),
                                 (1, c.low.iloc[i], L[a:z] < c.low.iloc[i])):
            dead = T[a + through.argmax()] if through.any() else end - pd.Timedelta(minutes=1)
            out.append((side, x, live, dead))
    return out


def liquidity_last_4h(df, p=Params(target_r=1.5), pullback=True, log=None):
    """The same setup, with the last finished 4-hour candle's high and low as the levels."""
    return liquidity_4h(df, p, pullback, log, last_candle_levels_4h)


def liquidity_4h(df, p=Params(target_r=1.5), pullback=True, log=None, find=swing_levels_4h):
    """The same setup, with 4-hour swing highs and lows as the key levels."""
    levels, out = find(df), []
    for date, day, *_ in sessions(df):
        midnight = pd.Timestamp(date)
        nine30, close = midnight + pd.Timedelta(hours=9.5), midnight + pd.Timedelta(hours=16)
        todays = [(s, x, max(live, nine30).tz_localize(day.index.tz),
                   dead.tz_localize(day.index.tz, ambiguous=False, nonexistent="shift_forward")) for s, x, live, dead in levels
                  if live < close and dead >= nine30]
        start = nine30.tz_localize(day.index.tz)
        a = df.index.searchsorted(start - pd.Timedelta(hours=5.5))
        bars = pd.concat([df.iloc[a:df.index.searchsorted(start)], day])
        out += [dict(date=date, **x) for x in trades_for_day(bars, start, todays, p, pullback, log)]
    return pd.DataFrame(out)
