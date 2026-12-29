import datetime as dt
from dataclasses import replace
import numpy as np
import pandas as pd
import pytest
from orb.account import Account, play
from orb.data import ET, load_ninjatrader, wrong_clock_months
from orb.strategy import Params, run

P = Params(slip_ticks=0, target_r=2.0)
RANGE = [(100, 110, 90, 100)] * 3                       # high 110, low 90


def day(bars, date="2025-03-04", fill=None):
    """5-minute candles from 9:30; the rest of the day sits at `fill`."""
    bars = list(bars)
    last = fill if fill is not None else bars[-1][3]
    bars += [(last,) * 4] * (78 - len(bars))
    idx = pd.date_range(f"{date} 09:30", periods=78, freq="5min", tz=ET)
    return pd.DataFrame(bars, columns=["open", "high", "low", "close"], index=idx, dtype=float
                        ).assign(volume=1.0)


def flip(df):
    """Mirror prices around 100, turning a long setup into a short one."""
    out = 200 - df[["open", "high", "low", "close"]]
    return out.rename(columns={"high": "low", "low": "high"}).assign(volume=1.0)


BREAK, RETEST, CONFIRM = (108, 114, 107, 113), (113, 113, 109, 109.5), (109.5, 113, 109, 112)


@pytest.mark.parametrize("mirror", [False, True])
def test_full_setup_hits_target_both_sides(mirror):
    df = day([*RANGE, BREAK, RETEST, CONFIRM, (112, 120, 111, 119), (119, 157, 118, 156)])
    t = run(flip(df) if mirror else df, P).iloc[0]
    assert t.side == (-1 if mirror else 1)
    assert t.entry_time.time() == dt.time(10, 0)
    assert t.entry == (88 if mirror else 112) and t.stop == (110 if mirror else 90)
    assert t.reason == "target" and t.points == 44      # 2 x 22 risk


def test_no_retest_no_trade():
    assert run(day([*RANGE, BREAK, (113, 120, 112, 119)]), P).empty


def test_wick_through_line_is_not_a_break():
    assert run(day([*RANGE, (105, 114, 104, 109), (109, 109, 100, 101)]), P).empty


def test_no_confirmation_no_trade():
    assert run(day([*RANGE, BREAK, RETEST], fill=109), P).empty


def test_break_of_other_side_cancels_first():
    df = day([*RANGE, BREAK, RETEST, (109, 109, 85, 86), (86, 91, 85, 87), (87, 90, 84, 85)])
    assert run(df, P).iloc[0].side == -1


def test_stop_and_target_in_one_bar_counts_as_stop():
    t = run(day([*RANGE, BREAK, RETEST, CONFIRM, (112, 200, 80, 150)]), P).iloc[0]
    assert t.reason == "stop" and t.points == -22


def test_gap_through_stop_fills_at_open():
    t = run(day([*RANGE, BREAK, RETEST, CONFIRM, (112, 112, 110, 111), (80, 82, 78, 81)]), P).iloc[0]
    assert t.exit == 80


def test_touching_target_exactly_is_not_a_fill():
    t = run(day([*RANGE, BREAK, RETEST, CONFIRM, (112, 156, 111, 120)]), P).iloc[0]
    assert t.reason == "time" and t.exit_time.time() == dt.time(15, 50)


def test_retest_stop_and_slippage():
    df = day([*RANGE, BREAK, RETEST, CONFIRM])
    t = run(df, replace(P, stop="retest", slip_ticks=1)).iloc[0]
    assert t.stop == 108.75 and t.entry == 112.25


def test_later_bars_cannot_change_the_entry():
    a = day([*RANGE, BREAK, RETEST, CONFIRM], fill=112)
    b = day([*RANGE, BREAK, RETEST, CONFIRM, (112, 300, 111, 299)])
    cols = ["entry_time", "side", "entry", "stop"]
    assert (run(a, P).iloc[0][cols] == run(b, P).iloc[0][cols]).all()


def test_half_day_skipped():
    assert run(day([*RANGE, BREAK, RETEST, CONFIRM]).iloc[:40], P).empty


def test_account_rules():
    live = Account("x", 200, 0, float("inf"), 1)
    assert play(live, [10], [10], [-1])["final"] == 248          # 10 pts = $50 - $2
    r = play(live, [35], [20], [-35])                            # margin call mid-trade
    assert r["dead"] and r["final"] < 50
    assert play(Account("x", 200, 0, 40, 1), [10], [10], [0])["skipped"] == 1
    sim = Account("x", 100_000, 98_000, 200, 10)
    assert play(sim, [10], [10], [0])["final"] == 100_000 + 3 * 48  # 200 // 52 = 3
    assert play(sim, [10] * 20, [-10] * 20, [-10] * 20)["dead"]


def test_ninjatrader_file_and_timezone(tmp_path):
    f = tmp_path / "a.txt"
    start = pd.Timestamp("2025-07-01 13:01")                     # UTC; 9:01 ET, end-stamped
    f.write_text("".join(
        f"{start + pd.Timedelta(minutes=i):%Y%m%d %H%M%S};5;6;4;5;{100 if i < 30 else 900}\n"
        for i in range(60)))
    df = load_ninjatrader(f)
    assert df.index[0] == pd.Timestamp("2025-07-01 09:00", tz=ET)
    assert wrong_clock_months(df) == []


def test_clock_wrong_for_only_part_of_the_year_is_caught():
    days = []
    for d, open_minute in (("2025-01-06", 570), ("2025-07-07", 630)):
        idx = pd.date_range(f"{d} 08:00", periods=240, freq="1min", tz=ET)
        m = idx.hour * 60 + idx.minute
        days.append(pd.DataFrame(dict(open=5.0, high=6.0, low=4.0, close=5.0,
                                      volume=np.where(m >= open_minute, 900.0, 100.0)), index=idx))
    assert wrong_clock_months(pd.concat(days)) == ["2025-07"]


def test_no_edge_on_random_walk():
    """On pure noise the engine must not manufacture a profit (before costs)."""
    rng = np.random.default_rng(1)
    days = []
    for d in pd.bdate_range("2023-01-02", periods=500):
        px = 5000 + np.cumsum(np.round(rng.normal(0, 2, (390, 10)) * 4) / 4, axis=None).reshape(390, 10)
        o = np.r_[5000, px[:-1, -1]]
        days.append(pd.DataFrame(
            dict(open=o, high=np.maximum(px.max(1), o), low=np.minimum(px.min(1), o),
                 close=px[:, -1], volume=1.0),
            index=pd.date_range(f"{d.date()} 09:30", periods=390, freq="1min", tz=ET)))
    t = run(pd.concat(days), P)
    r = t.points / t.risk
    assert len(t) > 300
    assert abs(r.mean()) < 3 * r.std() / len(r) ** 0.5
