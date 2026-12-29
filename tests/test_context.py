import numpy as np
import pandas as pd
from orb.context import day_table, shift_open, snapshots
from orb.data import ET


def market(n=30, seed=3):
    rng = np.random.default_rng(seed)
    parts = []
    for d in pd.bdate_range("2025-01-06", periods=n):
        idx = pd.date_range(pd.Timestamp(d.date()) - pd.Timedelta(hours=6), periods=1320, freq="1min").tz_localize(ET)
        c = 5000 + np.cumsum(rng.normal(0, 1.5, 1320))
        o = np.r_[c[0], c[:-1]]
        parts.append(pd.DataFrame(dict(open=o, high=np.maximum(o, c) + .3, low=np.minimum(o, c) - .3,
                                       close=c, volume=1.0), index=idx))
    return pd.concat(parts)


def test_signals_before_the_open_ignore_what_comes_after():
    df = market()
    a = day_table(df, 1, 0.25)
    last = a.date.iloc[-1]
    x = df.copy()
    x.loc[x.index > pd.Timestamp(f"{last} 09:30", tz=ET), ["open", "high", "low", "close"]] += 300
    b = day_table(x, 1, 0.25)
    cols = [c for c in a if c.startswith("s_")]
    assert (a.iloc[-1][cols] == b.iloc[-1][cols]).all()


def test_snapshot_sees_break_gap_and_keeps_only_untouched_swings():
    idx = pd.date_range("2025-01-06 08:00", periods=9, freq="5min")
    h = [101, 102, 105, 103, 103, 108, 112, 113, 113]
    l = [99, 100, 101, 101, 101, 102, 107, 109, 110]
    c = [100, 101, 103, 102, 102, 107, 111, 112, 112]
    s = snapshots(pd.DataFrame(dict(open=c, high=h, low=l, close=c), index=idx), 5,
                  pd.DatetimeIndex([idx[-1] + pd.Timedelta("5min")]), [10])[0]
    assert s["bos"] == 1 and (1, 103, 107) in s["gaps"] and 105 not in s["highs"]


def test_foreign_open_reads_as_930():
    t = pd.DatetimeIndex(["2025-07-01 07:00", "2025-01-02 08:00"], tz="UTC").tz_convert(ET)
    out = shift_open(pd.DataFrame(dict(x=[1, 2]), index=t), "Europe/Berlin", "9h")
    assert set(out.index.strftime("%H:%M")) == {"09:30"}
