"""Other day-trading ideas, with rules fixed before looking at any results.

Every one is flat by 15:55 ET, decides only on finished bars, and enters at the next
bar's open. Each function returns the same trade table as orb.strategy.run.

momentum   After Zarattini, Aziz & Barbon (2024). At each half hour from 10:00, buy if
           price is further above the open than is usual for that time of day (average
           of the last 14 days), sell if further below. Leave when a later half-hour
           check finds price back inside. Added here: a hard stop at the 9:30 open, and
           no VWAP exit, because this data has no volume.
last_half  After Gao, Han, Li & Zhou (2018). At 15:30, trade in the direction of the move
           from yesterday's close to 10:00. Stop: twice the usual size of that last move.
gap_fade   If the open is 0.3% or more from yesterday's close, trade back toward that
           close from 9:31. Target 1.5x risk, with the stop placed so that the target is
           about yesterday's close.
"""
from dataclasses import replace
import datetime as dt
import numpy as np
import pandas as pd
from .bos_fvg import bos_fvg
from .liquidity import liquidity, liquidity_4h, liquidity_last_4h
from .strategy import Params, sessions, simulate

CHECKS = [dt.time(h, m) for h in range(10, 16) for m in (0, 30)]
LOOKBACK = 14
MIN_GAP = 0.003
BASE = Params(target_r=None)


def _days(df):
    """Yield (date, day, open, previous close or None, close at each check time)."""
    prev_date = prev_close = None
    for date, day, *_ in sessions(df):
        # A close from more than 5 days ago means missing data, not a weekend.
        prev = prev_close if prev_date and (date - prev_date).days <= 5 else None
        times = np.array([t.hour * 60 + t.minute for t in day.index])
        close = day.close.to_numpy()
        at = np.array([close[times < c.hour * 60 + c.minute][-1] for c in CHECKS])
        yield date, day, day.open.iloc[0], prev, at
        prev_date, prev_close = date, close[-1]


def _at(day, t):
    return day.index[0].normalize() + pd.Timedelta(hours=t.hour, minutes=t.minute)


def momentum(df, p=BASE):
    out, moves = [], []
    for date, day, op, prev, at in _days(df):
        if prev is not None and len(moves) >= LOOKBACK:
            usual = np.mean(moves[-LOOKBACK:], axis=0)
            top, bottom = max(op, prev) * (1 + usual), min(op, prev) * (1 - usual)
            side_at = np.where(at > top, 1, np.where(at < bottom, -1, 0))
            i = 0
            while i < len(CHECKS):
                side = int(side_at[i])
                if not side:
                    i += 1
                    continue
                j = i + 1
                while j < len(CHECKS) and side_at[j] == side:
                    j += 1
                end = CHECKS[j] if j < len(CHECKS) else p.flat
                trade = simulate(day, _at(day, CHECKS[i]), side, op, replace(p, flat=end))
                if trade:
                    out.append(dict(date=date, **trade))
                    if trade["reason"] == "stop":      # next check after the stop
                        while i < len(CHECKS) and _at(day, CHECKS[i]) <= trade["exit_time"]:
                            i += 1
                        continue
                i = j
        moves.append(np.abs(at / op - 1))
    return pd.DataFrame(out)


def last_half(df, p=BASE):
    out, sizes = [], []
    for date, day, op, prev, at in _days(df):
        if prev is not None and len(sizes) >= LOOKBACK and at[0] != prev:
            side = 1 if at[0] > prev else -1
            stop = at[-1] - side * 2 * np.mean(sizes[-LOOKBACK:])
            trade = simulate(day, _at(day, dt.time(15, 30)), side, stop, p)
            if trade:
                out.append(dict(date=date, **trade))
        sizes.append(abs(day.close.iloc[-1] - at[-1]))
    return pd.DataFrame(out)


def gap_fade(df, p=replace(BASE, target_r=1.5)):
    out = []
    for date, day, op, prev, at in _days(df):
        if prev is None or abs(op / prev - 1) < MIN_GAP:
            continue
        side = 1 if op < prev else -1
        first = day.close.iloc[0]                      # the 9:30 bar has finished
        room = side * (prev - first)
        if room <= 0:                                  # already filled
            continue
        trade = simulate(day, _at(day, dt.time(9, 31)), side, first - side * room / 1.5, p)
        if trade:
            out.append(dict(date=date, **trade))
    return pd.DataFrame(out)


ALL = dict(momentum=momentum, last_half=last_half, gap_fade=gap_fade, bos_fvg=bos_fvg, liquidity=liquidity,
           liquidity_4h=liquidity_4h, liquidity_last_4h=liquidity_last_4h)
