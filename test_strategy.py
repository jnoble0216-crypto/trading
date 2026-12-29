from datetime import datetime

import numpy as np
import pandas as pd
import pytest

from backtest import option_return
from data import NY, parse
from strategy import call_price, find_cup, qqq_filter, strike_for_delta


def cup(depth=20.0, last=101.0, last_volume=200.0, v_shape=False):
    x = np.linspace(-1, 1, 80)
    bowl = 100 - depth * (1 - (np.abs(x) ** 0.3 if v_shape else x ** 2))
    close = np.concatenate([np.linspace(60, 99, 160), bowl[:-1], [last]])
    volume = np.full(len(close), 100.0)
    volume[-1] = last_volume
    return close, volume, len(close) - 1


def state(**k):
    r = find_cup(*cup(**k))
    return r and r["state"]


def test_cup_states():
    assert state() == "breakout"
    assert state(last_volume=100) == "weak breakout"
    assert state(last=98) == "forming"


def test_not_cups():
    assert state(depth=5) is None
    assert state(depth=45) is None
    assert state(v_shape=True) is None
    assert state(last=90) is None


def test_cup_ignores_the_future():
    c, v, t = cup()
    more = np.full(30, 500.0)
    assert find_cup(np.append(c, more), np.append(v, more), t) == find_cup(c, v, t)


def test_qqq_filter():
    s = pd.Series(np.append(np.linspace(100, 200, 300), 150.0))
    on = qqq_filter(s)
    assert on.iloc[-2] and not on.iloc[-1] and not on.iloc[100]


def test_option_maths():
    assert call_price(100, 100, 1, 0.2) == pytest.approx(9.925, abs=0.01)
    k = strike_for_delta(100, 60 / 365, 0.4)
    slope = (call_price(100.01, k, 60 / 365, 0.4) - call_price(99.99, k, 60 / 365, 0.4)) / 0.02
    assert slope == pytest.approx(0.65, abs=0.001)


def test_unfinished_bar_is_dropped():
    ts = [int(datetime(2026, 12, d, 9, 30, tzinfo=NY).timestamp()) for d in (28, 29)]
    raw = {"chart": {"result": [{"timestamp": ts, "indicators": {"quote": [
        {"open": [1, 2], "close": [1, 2], "volume": [1, 2]}]}}]}}
    assert len(parse(raw, datetime(2026, 12, 29, 12, 0, tzinfo=NY))) == 1
    assert len(parse(raw, datetime(2026, 12, 29, 17, 0, tzinfo=NY))) == 2


def test_call_spread():
    def r(s1, short=0.30, cost=0.0):
        return option_return(100, s1, 39, 0.4, 1.0, cost, short)
    assert r(100, None) < r(100) < 0           # flat stock: the spread decays less
    assert r(200) == pytest.approx(r(300), abs=0.01)  # gain is capped
    assert r(300) < r(300, None)
    assert r(1) == -1                          # can't lose more than was paid
    assert r(110, cost=0.03) < r(110)
