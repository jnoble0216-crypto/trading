import numpy as np
import pytest
from bounce_study import exit_trade, find


def arrays(c):
    c = np.array(c, float)
    return np.r_[c[0], c[:-1]], c, c, c, np.arange(565, 565 + len(c))   # open, high, low, close, minute


def test_bounce_enters_next_bar_with_stop_beyond_the_low():
    o, h, l, c, m = arrays([100, 94, 90, 92, 95, 96])
    assert find(o, h, l, c, m, 100, 10, "bounce", 0.5) == (5, 1, 95, 89.75)


def test_fade_waits_for_the_line_and_sells():
    o, h, l, c, m = arrays([100, 94, 90, 96, 100, 99])
    assert find(o, h, l, c, m, 100, 10, "fade", 0.25) == (5, -1, 100, 102.5)


def test_no_setup_without_a_real_drop_or_in_time():
    assert find(*arrays([100, 97, 100, 100]), 100, 10, "bounce", 0.5) is None
    assert find(*arrays([100] + [94] * 70 + [99, 99]), 100, 10, "bounce", 0.5) is None


def test_signal_ignores_later_bars():
    a, b = arrays([100, 94, 90, 95, 96, 97]), arrays([100, 94, 90, 95, 96, 20])
    assert find(*a, 100, 10, "bounce", 0.5) == find(*b, 100, 10, "bounce", 0.5)


@pytest.mark.parametrize("path,want", [([100, 104, 110], 10), ([100, 96, 94], -5), ([100, 101, 102], 2)])
def test_exits(path, want):
    o, h, l, c, m = arrays(path)
    assert exit_trade(o, h, l, c, m, 0, 1, 100, 95, 110) == want


def test_both_touched_is_a_loss():
    one = np.array([100.0])
    assert exit_trade(one, one + 20, one - 20, one, np.array([600]), 0, 1, 100, 95, 110) == -5
