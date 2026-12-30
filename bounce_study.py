"""python bounce_study.py      trade the drop from the pre-open line and the bounce back (Nasdaq)

Setup: price trades 0.5 u from the 8:30-9:25 median price between 9:25 and 10:00 (u = average
opening range). `extreme` is the furthest point so far.
  bounce    a 1-minute close wins back `part` of the move by 10:30: trade toward the line, stop just
            beyond the extreme
  fade      price is back within 0.05 u of the line by 10:30: trade away from it again, stop `part` u
            past the line
Entry is the next bar's open. One trade a day, flat at 15:55. If a bar touches both the stop and the
target, it counts as a loss. Settings are picked on days before CUT, then checked on days after it."""
import datetime as dt
import sys
import numpy as np
import pandas as pd
from orb.data import load_csv

COST, TICK, DOLLARS = 1.5, 0.25, 2          # points per round trip incl. slippage; MNQ $ per point
CUT = dt.date(2024, 8, 7)
TARGETS = [0.5, 1, 1.5, 2, 3, "line"]
SETUPS = [("bounce", 0.25), ("bounce", 0.5), ("bounce", 0.75), ("fade", 0.25), ("fade", 0.5)]


def find(o, h, l, c, m, line, u, setup, part):
    """Arrays from 9:25, mirrored so that price left DOWNWARD. Returns (bar, side, entry, stop)."""
    low, left = np.inf, False
    for i in range(len(m) - 1):
        if m[i] >= 630 or (not left and m[i] >= 600):
            return None
        if left and l[i] >= low:
            if setup == "bounce" and c[i] >= low + part * (line - low):
                return i + 1, 1, o[i + 1], low - TICK
            if setup == "fade" and h[i] >= line - 0.05 * u:
                return i + 1, -1, o[i + 1], line + part * u
        low = min(low, l[i])
        left = left or l[i] <= line - 0.5 * u
    return None


def exit_trade(o, h, l, c, m, i, side, entry, stop, target):
    """Points before costs."""
    for j in range(i, len(m)):
        if m[j] >= 955:
            return side * (o[j] - entry)
        if side * ((l if side == 1 else h)[j] - stop) <= 0:
            return min(side * (stop - entry), side * (o[j] - entry) if j > i else 0)
        if side * ((h if side == 1 else l)[j] - target) >= 0:
            return side * (target - entry)
    return side * (c[-1] - entry)


def mornings(df):
    m = df.index.hour * 60 + df.index.minute
    df = df[(m >= 510) & (m < 960)]
    m = df.index.hour * 60 + df.index.minute
    x = df[(m >= 570) & (m < 585)]
    g = x.groupby(x.index.date)
    u = (g.high.max() - g.low.min()).rolling(14).mean().shift(1)
    for date, day in df.groupby(df.index.date):
        t = np.array([s.hour * 60 + s.minute for s in day.index])
        if (t < 565).sum() >= 8 and t[-1] >= 900 and u.get(date, 0) > 0:
            k = t >= 565
            yield date, u[date], day.close[~k].median(), t[k], *(day[c].to_numpy()[k] for c in ("open", "high", "low", "close"))


def trades(df):
    rows = []
    for date, u, line, m, o, h, l, c in mornings(df):
        for flip in (1, -1):             # 1: dropped first. -1: rose first, seen upside down
            a = (o, h, l, c) if flip == 1 else (-o, -l, -h, -c)
            for setup, part in SETUPS:
                s = find(*a, m, flip * line, u, setup, part)
                if not s:
                    continue
                i, side, entry, stop = s
                risk = side * (entry - stop)
                if risk < 0.05 * u:
                    continue
                for t in TARGETS:
                    if t == "line" and (setup == "fade" or flip * line - entry < 4 * COST):
                        continue
                    goal = flip * line if t == "line" else entry + side * t * risk
                    p = exit_trade(*a, m, i, side, entry, stop, goal) - COST
                    rows.append((date, "drop" if flip == 1 else "rise", setup, part, str(t), risk, p, m[i]))
    return pd.DataFrame(rows, columns="date first setup part target risk points minute".split())


def score(t):
    p, r = t.points, t.points / t.risk
    win, loss = p[p > 0], -p[p <= 0]
    d = (p * DOLLARS).cumsum()
    return pd.Series(dict(n=len(t), win=len(win) / len(t), avg_win=win.mean() * DOLLARS, avg_loss=loss.mean() * DOLLARS,
                          R=r.mean(), t=r.mean() / r.std() * len(r) ** .5, gross=(r + COST / t.risk).mean(),
                          dollars=p.sum() * DOLLARS, drop=(d.cummax().clip(lower=0) - d).max()))


def main():
    pd.set_option("display.width", 200)
    t = trades(load_csv("data/NSXUSD_histdata_1m.csv"))
    t.to_pickle("results/bounce.pkl")
    keys = ["first", "setup", "part", "target"]
    old, new = t[t.date < CUT], t[t.date >= CUT]
    a, b = (x.groupby(keys)[["points", "risk"]].apply(score) for x in (old, new))
    j = a.join(b, rsuffix="_new")
    print(j[["n", "win", "avg_win", "avg_loss", "R", "t", "gross", "n_new", "win_new", "avg_win_new", "avg_loss_new", "R_new", "t_new", "dollars_new", "drop_new"]].round(3).to_string())


if __name__ == "__main__":
    sys.exit(main())
