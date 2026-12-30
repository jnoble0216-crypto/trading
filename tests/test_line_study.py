import pandas as pd
import pytest
from line_study import bounce, one_day
from orb.data import ET


def day(path):
    """5-minute bars: 8:30-9:20 flat at 100, then the given closes from 9:25."""
    c = [100.0] * 11 + path + [path[-1]] * (30 - len(path))
    idx = pd.date_range("2025-03-04 08:30", periods=len(c), freq="5min", tz=ET)
    return pd.DataFrame(dict(open=c, high=c, low=c, close=c), index=idx)


@pytest.mark.parametrize("s", [1, -1])
def test_leave_return_leave(s):
    r = one_day(day([100, 100 + 3 * s, 100 + 6 * s, 100.0, 100 + 2 * s, 100 + 7 * s]), 10)
    assert (r["line"], r["side"], r["back"], r["again"], r["minutes"]) == (100, s, True, True, 10)


def test_small_move_and_no_return():
    assert one_day(day([100, 96, 100]), 10)["side"] == 0
    r = one_day(day([100, 94, 89, 92]), 10)
    assert r["side"] == -1 and not r["back"] and r["further"]


def test_return_after_1030_does_not_count():
    assert not one_day(day([100, 94] + [94] * 12 + [100]), 10)["back"]


@pytest.mark.parametrize("s", [1, -1])
def test_partial_bounce(s):
    p = lambda *v: day([100 + s * x for x in v])
    assert bounce(p(0, 6, 8, 5, 4, 0), 10, s) == (True, True)
    assert bounce(p(0, 6, 8, 5, 4, 9), 10, s) == (True, False)
    assert bounce(p(0, 6, 8, 5, 4, 9), 10, s, part=0.75)[0] is False
    assert bounce(p(0, 6, 8, 5), 10, s) == (False, None)
    assert bounce(p(0, 3), 10, s) is None
