"""python line_study.py      how often does price leave the pre-open line and come back?

line     the median close from 8:30 to 9:25 ET
u        the average 9:30-9:45 range over the last 14 days
leave    price trades at least 0.5 u away from the line between 9:25 and 10:00
return   a later bar comes within 0.05 u of the line by 10:30
again    after the return, price goes 0.5 u away on the first side before 0.5 u on the other
further  the comparison: price goes another 0.5 u further out instead, before returning

Nasdaq prices are HistData to 2026-11-13 (1-minute), then MNQ from Yahoo (5-minute)."""
import datetime as dt
import numpy as np
import pandas as pd
from orb.data import load_csv

AWAY, NEAR = 0.5, 0.05


def one_day(day, u, away=AWAY, near=NEAR):
    """`day`: bars from 8:30. Returns None on an incomplete morning."""
    t = np.array([x.hour * 60 + x.minute for x in day.index])
    before = day.close[(t >= 510) & (t < 565)]
    rest, m = day[t >= 565], t[t >= 565]
    if len(before) < 8 or len(rest) < 13 or m[-1] < 620:
        return None
    line, h, l = before.median(), rest.high.to_numpy(), rest.low.to_numpy()
    r = dict(line=line, side=0, back=False, further=False, again=None, reach=0.0)
    for i in range(len(m)):
        if m[i] >= 600:
            return r
        up, down = h[i] >= line + away * u, l[i] <= line - away * u
        if up or down:
            break
    else:
        return r
    s = r["side"] = 1 if up and not down else -1 if down and not up else int(np.sign(rest.close.iloc[i] - line)) or 1
    out, back = (h, l) if s == 1 else (l, h)
    r["reach"] = abs(out[i] - line)
    for j in range(i + 1, len(m)):
        if m[j] >= 630:
            break
        if s * (back[j] - line) <= near * u:
            r["back"] = True
            r["minutes"] = int(m[j] - 570)
            for k in range(j + 1, len(m)):
                a, b = s * (out[k] - line) >= away * u, s * (back[k] - line) <= -away * u
                if a or b:
                    r["again"] = bool(a and not b)
                    break
            break
        r["reach"] = max(r["reach"], abs(out[j] - line))
        if s * (out[j] - line) >= 2 * away * u:
            r["further"] = True
    return r


def bounce(day, u, side=-1, part=0.5, away=AWAY):
    """Looser version: after leaving on `side`, price gives back `part` of the move by 10:30.

    Returns None if it never left, else (gave back?, then reached the line before a new extreme?)."""
    t = np.array([x.hour * 60 + x.minute for x in day.index])
    line = day.close[(t >= 510) & (t < 565)].median()
    rest, m = day[t >= 565], t[t >= 565]
    # measure everything as distance from the line in the direction it left
    far = (side * (rest.high if side == 1 else rest.low) - side * line).to_numpy()
    near = (side * (rest.low if side == 1 else rest.high) - side * line).to_numpy()
    left, top = False, 0.0
    for i in range(len(m)):
        if m[i] >= 630 or (not left and m[i] >= 600):
            break
        if left and far[i] <= top and near[i] <= top * (1 - part):
            for j in range(i, len(m)):
                if far[j] > top:
                    return True, False
                if near[j] <= 0:
                    return True, True
            return True, None
        top = max(top, far[i])
        left = left or far[i] >= away * u
    return (False, None) if left else None


def study(df, **kw):
    m = df.index.hour * 60 + df.index.minute
    df = df[(m >= 510) & (m < 960)]
    m = df.index.hour * 60 + df.index.minute
    opening = df[(m >= 570) & (m < 585)]
    g = opening.groupby(opening.index.date)
    width = g.high.max() - g.low.min()
    u = width.rolling(14).mean().shift(1)
    rows = []
    for date, day in df.groupby(df.index.date):
        if date in u.index and u[date] > 0:
            r = one_day(day, u[date], **kw)
            if r:
                for side, name in ((-1, "down"), (1, "up")):
                    for part in (0.5, 0.75):
                        b = bounce(day, u[date], side, part)
                        r[f"{name}{int(part * 100)}"], r[f"{name}{int(part * 100)}_line"] = b if b else (None, None)
                rows.append(dict(date=date, u=u[date], **r))
    return pd.DataFrame(rows)


def report(name, t):
    left = t[t.side != 0]
    back = left[left.back]
    d, up = back[back.side == -1], back[back.side == 1]
    known = back[back.again.notna()]
    print(f"{name}: {len(t)} days | left the line {len(left)} | came back {len(back)} "
          f"({len(back) / len(t):.0%} of days, {len(back) / len(left):.0%} of the times it left)")
    print(f"   down then back {len(d)}, up then back {len(up)} | left down {(left.side == -1).sum()} | "
          f"went another {AWAY} u further first {left.further.mean():.0%} | median return {back.minutes.median():.0f} min after 9:30")
    print(f"   after coming back: away again on the same side first {known.again.astype(bool).sum()} of {len(known)}; "
          f"down-back-down {int((d.again == True).sum())}")
    for name in ("down", "up"):
        for part in ("50", "75"):
            k = t[name + part]
            n = t.loc[k == True, name + part + "_line"].dropna()
            print(f"   left {name} {k.notna().sum()}, gave back {part}% by 10:30: {(k == True).sum()}; "
                  f"then reached the line before a new extreme {(n == True).sum()} of {len(n)}")


def main():
    cut = dt.date(2026, 11, 13)
    a = study(load_csv("data/NSXUSD_histdata_1m.csv"))
    b = study(load_csv("data/MNQ_yahoo_5m.csv", minutes=5))
    both = a.merge(b, on="date", suffixes=("", "_b"))
    print(f"overlap {len(both)} days, same answer on {((both.side == both.side_b) & (both.back == both.back_b)).sum()}")
    t = pd.concat([a[a.date <= cut], b[b.date > cut]])
    y = pd.Series([x.year for x in t.date], index=t.index)
    now = t[y == 2026]
    print(now.tail(1).to_string())
    report("2026", now)
    print(now[now.back].groupby([d.month for d in now[now.back].date]).size().to_dict())
    for k in range(2019, 2026):
        report(str(k), t[y == k])
    report("2019-2026", t)
    now.to_csv("results/line_2026.csv", index=False)


if __name__ == "__main__":
    main()
