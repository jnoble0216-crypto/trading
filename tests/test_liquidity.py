import datetime as dt
import numpy as np
import pandas as pd
import pytest
from orb.data import ET
from orb.liquidity import (Structure, liquidity, liquidity_4h, liquidity_last_4h,
                           last_candle_levels_4h, swing_levels_4h, trades_for_day)
from orb.strategy import Params

P = Params(slip_ticks=0, target_r=1.5)


def feed(s, bars):
    return [s.close(*b) for b in bars]


def test_structure_break_needs_confirmed_swing_and_a_close():
    s = Structure(0.0002)
    r = feed(s, [(101, 99, 100), (102, 100, 101), (105, 101, 103), (104, 101, 102), (103, 101, 102),
                 (106, 102, 104), (107, 103, 106)])
    assert r[5][0] == set() and r[6][0] == {1}


def test_inverse_gap_is_a_shift():
    s = Structure(0.0002)
    r = feed(s, [(100, 98, 99), (104, 99, 104), (107, 102, 106), (106, 101, 101.5), (102, 97, 98)])
    assert r[2][1] == (1, 102, 100)            # up gap between 100 and 102
    assert r[3][0] == set() and r[4][0] == {-1}


def path_day(mirror=False):
    """Sweep the low at 98, turn up on 5m, leave a gap, pull back, trigger on 1m."""
    # 1-minute closes, five per 5-minute candle, from 9:30.
    five = [[101, 101, 101, 101, 101], [101, 102, 103, 102, 101], [100, 100, 100, 100, 100],
            [100, 99, 99, 99, 99], [99, 98, 97, 98, 99],            # 9:52 trades under 98
            [100, 102, 104, 105, 106],                              # closes over the 103 swing
            [107, 108, 109, 109, 109], [109, 110, 110, 110, 110],   # gap completes
            [109, 107, 106, 105, 106], [107, 106, 105.5, 106, 106.5], [107, 108, 109, 111, 112]]
    c = np.array([x for f in five for x in f] + [112.0] * 40, float)
    if mirror:
        c = 200 - c
    o = np.r_[c[0], c[:-1]]
    idx = pd.date_range("2025-03-04 09:30", periods=len(c), freq="1min", tz=ET)
    return pd.DataFrame(dict(open=o, high=np.maximum(o, c), low=np.minimum(o, c), close=c), index=idx)


@pytest.mark.parametrize("mirror", [False, True])
def test_full_sequence(mirror):
    side = -1 if mirror else 1
    d = path_day(mirror)
    level = 102 if mirror else 98
    t = trades_for_day(d, d.index[0], [(side, level)], P)
    assert len(t) == 1
    assert t[0]["side"] == side
    assert dt.time(10, 10) < t[0]["entry_time"].time() < dt.time(10, 25)
    assert abs(t[0]["stop"] - (94.75 if mirror else 105.25)) < 1e-9   # one tick past the later 105.5 swing
    # An open already beyond the level is not a sweep.
    assert trades_for_day(d, d.index[0], [(side, 98 if mirror else 102)], P) == []
    # The same day without a sweep must give nothing.
    assert trades_for_day(d, d.index[0], [(side, 150 if mirror else 50)], P) == []


def test_4h_swing_goes_live_late_and_dies_when_taken():
    idx = pd.date_range("2025-03-03 18:00", periods=36 * 60, freq="1min", tz=ET)
    px = np.repeat([100.0, 99, 95, 98, 99, 97, 94, 96, 97], 240)    # low of 95 at 02:00
    df = pd.DataFrame(dict(open=px, high=px, low=px, close=px, volume=1.0), index=idx)
    ts = pd.Timestamp
    assert (1, 95.0, ts("2025-03-04 14:00"), ts("2025-03-04 18:00")) in swing_levels_4h(df)


def test_last_4h_candle_is_replaced_by_the_next():
    idx = pd.date_range("2025-03-03 18:00", periods=16 * 60, freq="1min", tz=ET)
    px = np.repeat([100.0, 101, 100.5, 102], 240)
    got = last_candle_levels_4h(pd.DataFrame(dict(open=px, high=px, low=px, close=px, volume=1.0), index=idx))
    ts = pd.Timestamp
    assert (1, 101.0, ts("2025-03-04 02:00"), ts("2025-03-04 02:00")) in got     # taken at once
    assert (-1, 101.0, ts("2025-03-04 02:00"), ts("2025-03-04 05:59")) in got    # never taken


@pytest.mark.parametrize("strategy", [liquidity, liquidity_4h, liquidity_last_4h])
def test_the_future_cannot_change_past_entries(strategy):
    rng = np.random.default_rng(7)
    parts = []
    for d in pd.bdate_range("2025-01-06", periods=60):
        idx = pd.date_range(pd.Timestamp(d.date()) - pd.Timedelta(hours=6), periods=1320, freq="1min").tz_localize(ET)
        c = 5000 + np.cumsum(rng.normal(0, 1.5, 1320))
        o = np.r_[c[0], c[:-1]]
        parts.append(pd.DataFrame(dict(open=o, high=np.maximum(o, c) + .3, low=np.minimum(o, c) - .3,
                                       close=c, volume=1.0), index=idx))
    df = pd.concat(parts)
    a = strategy(df)
    assert len(a) > 10
    cols = ["side", "entry", "stop"]
    for e in a.entry_time.iloc[::6]:
        x = df.copy()
        x.loc[x.index > e, ["open", "high", "low", "close"]] += 500
        b = strategy(x)
        assert (b[b.entry_time == e][cols].to_numpy() == a[a.entry_time == e][cols].to_numpy()).all()
