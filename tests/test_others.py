import datetime as dt
import numpy as np
import pandas as pd
import pytest
from orb.data import ET
from orb.others import ALL, gap_fade, last_half, momentum


def flat_day(date, px=100.0):
    idx = pd.date_range(f"{date} 09:30", periods=390, freq="1min", tz=ET)
    return pd.DataFrame(dict(open=px, high=px, low=px, close=px, volume=1.0), index=idx)


def history(n=16):
    """Quiet days that each drift 1 point by 10:00 and end where they began."""
    out = []
    for d in pd.bdate_range("2025-01-06", periods=n):
        x = flat_day(d.date())
        x.iloc[20:380, :4] = 101.0
        out.append(x)
    return out


def test_momentum_enters_on_unusual_move_and_leaves_when_it_fades():
    day = flat_day("2025-01-28")
    day.iloc[40:100, :4] = 105.0                      # 10:10 to 11:09, usual move is 1%
    t = momentum(pd.concat(history() + [day]))
    t = t[t.date == dt.date(2025, 1, 28)]
    assert len(t) == 1
    r = t.iloc[0]
    assert (r.side, r.entry_time.time(), r.stop) == (1, dt.time(10, 30), 100)
    assert r.reason == "stop" and r.exit_time.time() == dt.time(11, 10)


def test_momentum_soft_exit_at_half_hour():
    day = flat_day("2025-01-28")
    day.iloc[40:100, :4] = 105.0
    day.iloc[100:, :4] = 100.5                        # inside the band, above the stop
    r = momentum(pd.concat(history() + [day])).iloc[-1]
    assert r.reason == "time" and r.exit_time.time() == dt.time(11, 29)


def test_last_half_follows_the_morning():
    day = flat_day("2025-01-28", 98.0)
    r = last_half(pd.concat(history() + [day])).iloc[-1]
    assert (r.side, r.entry_time.time()) == (-1, dt.time(15, 30))


def test_gap_fade_only_on_big_gaps():
    small = pd.concat([flat_day("2025-01-06"), flat_day("2025-01-07", 100.2)])
    assert gap_fade(small).empty
    r = gap_fade(pd.concat([flat_day("2025-01-06"), flat_day("2025-01-07", 103)])).iloc[0]
    assert (r.side, r.entry_time.time(), r.stop) == (-1, dt.time(9, 31), 105)


@pytest.mark.parametrize("name", [n for n in ALL if "liquidity" not in n])   # liquidity needs overnight bars
def test_the_future_cannot_change_past_entries(name):
    rng = np.random.default_rng(5)
    days = []
    for d in pd.bdate_range("2025-01-06", periods=40):
        c = 5000 + rng.normal(0, 20) + np.cumsum(rng.normal(0, 3, 390))
        o = np.r_[c[0], c[:-1]]
        days.append(pd.DataFrame(dict(open=o, high=np.maximum(o, c) + 1, low=np.minimum(o, c) - 1,
                                      close=c, volume=1.0),
                                 index=pd.date_range(f"{d.date()} 09:30", periods=390, freq="1min", tz=ET)))
    df = pd.concat(days)
    a = ALL[name](df)
    assert len(a) > 5
    cols = ["side", "entry", "stop"]
    for e in a.entry_time.iloc[::7]:
        changed = df.copy()
        # Leave the entry bar's open alone; change everything after it.
        changed.loc[changed.index > e, ["open", "high", "low", "close"]] += 500
        changed.loc[changed.index == e, "close"] = changed.high[e]
        b = ALL[name](changed)
        assert (b[b.entry_time == e][cols].to_numpy() == a[a.entry_time == e][cols].to_numpy()).all()
