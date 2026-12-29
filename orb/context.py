"""What a trader could see on the chart at the open, and what happened next.

`day_table` gives one row per day. Every `s_` column is a direction known before the
open (+1 up, -1 down, 0 none). `c_` columns are known when the opening range closes.
Distances are in units of `u`, the average 15-minute opening range of the last 14 days.

Definitions, all from finished candles:
  swing      a high above the two candles before and not below the two after
  bos        direction of the last close beyond the latest unbroken swing
  equal highs / lows   two swings, neither traded through, within 0.1 u of each other
  fair value gap       a three-candle gap of at least 0.05 u that price has not closed
"""
from dataclasses import replace
import numpy as np
import pandas as pd
from .data import ET
from .strategy import Params, find_signal, sessions, simulate

# minutes: how many days a level stays on the chart
FRAMES = {5: 1, 15: 3, 60: 7, 240: 20}
NAMES = {5: "5m", 15: "15m", 60: "1h", 240: "4h"}


def shift_open(df, tz, open_at):
    """Relabel a foreign market's clock so that its cash open reads as 9:30."""
    wall = df.index.tz_convert(tz).tz_localize(None)
    wall += pd.Timedelta(hours=9.5) - pd.Timedelta(open_at)
    out = df.set_axis(wall.tz_localize(ET, ambiguous="NaT", nonexistent="NaT"))
    out = out[out.index.notna()]
    return out[~out.index.duplicated()].sort_index()


def snapshots(wall, minutes, opens, units):
    """Chart state on one timeframe at each open: bos, swings and gaps still on the chart."""
    c = wall.resample(f"{minutes}min", offset="2h" if minutes == 240 else None).agg(
        dict(high="max", low="min", close="last")).dropna()
    h, l, cl = (c[k].to_numpy() for k in ("high", "low", "close"))
    end = c.index + pd.Timedelta(minutes=minutes)
    keep = np.timedelta64(FRAMES[minutes], "D")
    ends, out = end.to_numpy(), []
    bos, last_gap, swings, gaps, unbroken = 0, 0, {1: [], -1: []}, [], {1: None, -1: None}
    i = 0
    for op, u in zip(opens.to_numpy(), units):
        while i < len(c) and ends[i] <= op:
            swings[1] = [s for s in swings[1] if s[0] >= h[i]]
            swings[-1] = [s for s in swings[-1] if s[0] <= l[i]]
            # A gap is closed once price trades through all of it.
            gaps = [g for g in gaps if (l[i] > g[1] if g[0] == 1 else h[i] < g[2])]
            if i >= 4:
                k = i - 2
                if h[k] > max(h[k - 2:k]) and h[k] >= max(h[k + 1:i + 1]):
                    swings[1].append((h[k], ends[k]))
                    unbroken[1] = h[k]
                if l[k] < min(l[k - 2:k]) and l[k] <= min(l[k + 1:i + 1]):
                    swings[-1].append((l[k], ends[k]))
                    unbroken[-1] = l[k]
            for s in (1, -1):
                if unbroken[s] is not None and s * (cl[i] - unbroken[s]) > 0:
                    bos, unbroken[s] = s, None
            if i >= 2 and u > 0:
                if l[i] - h[i - 2] >= 0.05 * u:
                    gaps.append((1, h[i - 2], l[i], ends[i]))
                    last_gap = 1
                elif l[i - 2] - h[i] >= 0.05 * u:
                    gaps.append((-1, h[i], l[i - 2], ends[i]))
                    last_gap = -1
            i += 1
        for s in (1, -1):
            swings[s] = [x for x in swings[s] if op - x[1] <= keep]
        gaps = [g for g in gaps if op - g[3] <= keep]
        since = wall.iloc[wall.index.searchsorted(ends[i - 1]):wall.index.searchsorted(op)] if i else wall[:0]
        top, bot = (since.high.max(), since.low.min()) if len(since) else (-np.inf, np.inf)
        out.append(dict(bos=bos, last_gap=last_gap,
                        highs=[x[0] for x in swings[1] if x[0] >= top],
                        lows=[x[0] for x in swings[-1] if x[0] <= bot],
                        gaps=[g[:3] for g in gaps]))
    return out


def _pair(levels, u):
    """Prices of the equal levels in a list: two within 0.1 u of each other."""
    x = sorted(levels)
    return [(a, b) for a, b in zip(x, x[1:]) if b - a <= 0.1 * u]


def _draw(up, down):
    """Which side is closer: +1 above, -1 below, 0 if neither exists."""
    if up is None and down is None:
        return 0
    return 1 if down is None or (up is not None and up < down) else -1


def day_table(df, cost, tick, target_r=2.0):
    p = Params(target_r=target_r, tick=tick, slip_ticks=0)
    days = [(d, day, five, hi, lo) for d, day, five, hi, lo in sessions(df)]
    width = np.array([hi - lo for *_, hi, lo in days])
    units = np.array([width[max(0, i - 14):i].mean() if i >= 14 else 0 for i in range(len(days))])
    opens = pd.DatetimeIndex([pd.Timestamp(d[0]) + pd.Timedelta(hours=9.5) for d in days])
    wall = df.set_axis(df.index.tz_localize(None))
    snap = {m: snapshots(wall, m, opens, units) for m in FRAMES}
    rows = []
    for i, (date, day, five, hi, lo) in enumerate(days):
        u = units[i]
        if u <= 0 or (date - days[i - 1][0]).days > 5:
            continue
        a, b = wall.index.searchsorted(opens[i] - pd.Timedelta(hours=15.5)), wall.index.searchsorted(opens[i])
        night = wall.iloc[a:b]
        if len(night) < 30:
            continue
        before = days[i - 1][1]
        op, o15, o30 = day.open.iloc[0], day.close.iloc[14], day.close.iloc[min(29, len(day) - 1)]
        pdh, pdl, pdc = before.high.max(), before.low.min(), before.close.iloc[-1]
        onh, onl = night.high.max(), night.low.min()
        hour = night[night.index >= opens[i] - pd.Timedelta(hours=1)]
        r = dict(date=date, u=u, width=(hi - lo) / u, ret15=(o15 - op) / u, ret30=(o30 - op) / u,
                 s_gap=np.sign(op - pdc) * (abs(op - pdc) > 0.25 * u),
                 s_night_half=np.sign(op - (onh + onl) / 2),
                 s_outside_yesterday=int(op > pdh) - int(op < pdl),
                 s_last_hour=np.sign(op - hour.open.iloc[0]) if len(hour) else 0,
                 s_yesterday=np.sign(pdc - before.open.iloc[0]),
                 s_night_took_yesterday=int(onh > pdh) - int(onl < pdl),
                 s_nearer_night_level=_draw(onh - op if onh > op else None, op - onl if onl < op else None),
                 s_nearer_yesterday_level=_draw(pdh - op if pdh > op else None, op - pdl if pdl < op else None))
        levels = [("yesterday's high/low", 1, pdh), ("yesterday's high/low", -1, pdl),
                  ("overnight high/low", 1, onh), ("overnight high/low", -1, onl)]
        for m, state in snap.items():
            n, s = NAMES[m], state[i]
            eqh, eql = _pair(s["highs"], u), _pair(s["lows"], u)
            up = [x for g in s["gaps"] if (x := g[1]) > op]
            dn = [x for g in s["gaps"] if (x := g[2]) < op]
            eq_up = min((x[1] - op for x in eqh if x[0] > op), default=None)
            eq_dn = min((op - x[0] for x in eql if x[1] < op), default=None)
            r |= {f"s_bos_{n}": s["bos"], f"s_last_gap_{n}": s["last_gap"],
                  f"s_nearer_gap_{n}": _draw(min((x - op for x in up), default=None),
                                             min((op - x for x in dn), default=None)),
                  f"s_nearer_equal_{n}": _draw(eq_up, eq_dn)}
            paired = {x for q in eqh + eql for x in q}
            single_up = [x for x in s["highs"] if x > op and x not in paired]
            single_dn = [x for x in s["lows"] if x < op and x not in paired]
            for kind, side, price in (
                    (f"{n} equal highs/lows", 1, op + eq_up if eq_up else None),
                    (f"{n} equal highs/lows", -1, op - eq_dn if eq_dn else None),
                    (f"{n} single swing", 1, min(single_up, default=None)),
                    (f"{n} single swing", -1, max(single_dn, default=None)),
                    (f"{n} fair value gap", 1, min(up, default=None)),
                    (f"{n} fair value gap", -1, max(dn, default=None))):
                levels.append((kind, side, price))
        first30 = day.iloc[:30]
        r["levels"] = []
        for kind, side, price in levels:
            if price is None or not 0.1 <= side * (price - op) / u <= 4:
                continue
            d = abs(price - op)
            took = lambda q, sgn, x: bool((q.high >= op + d).any() if sgn == 1 else (q.low <= op - d).any())
            r["levels"].append((kind, round(d / u, 3), took(first30, side, d), took(first30, -side, d),
                                took(day, side, d), took(day, -side, d)))
        keys_up = [x for x in (pdh, onh) if x > hi]
        keys_dn = [x for x in (pdl, onl) if x < lo]
        r |= dict(c_open_candle=np.sign(o15 - op),
                  c_swept_night=int(lo < onl) - int(hi > onh))    # +1: took the low, so look up
        sig = find_signal(five, hi, lo, p)
        trade = sig and simulate(day, *sig, p)
        if trade:
            k = trade["side"]
            room = min((k * (x - trade["entry"]) for x in (keys_up if k == 1 else keys_dn)
                        if k * (x - trade["entry"]) > 0), default=np.inf)
            r |= dict(side=k, gross=trade["points"] / trade["risk"], reason=trade["reason"],
                      net=(trade["points"] - cost) / trade["risk"], entry_time=trade["entry_time"],
                      entry=trade["entry"], stop=trade["stop"], exit=trade["exit"],
                      exit_time=trade["exit_time"], hi=hi, lo=lo,
                      clear_road=int(room > target_r * trade["risk"]),
                      early=int(trade["entry_time"].hour < 11),
                      narrow=int(r["width"] < 0.8), wide=int(r["width"] > 1.2))
        rows.append(r)
    return pd.DataFrame(rows)
