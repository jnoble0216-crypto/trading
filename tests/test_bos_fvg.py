import datetime as dt
import pytest
from orb.bos_fvg import bos_fvg
from orb.strategy import Params
from test_orb import day, flip

P = Params(slip_ticks=0)
# Swing high of 105 on candle 3, confirmed by candle 5; candle 6 closes above it.
SWING = [(100, 101, 99, 100), (100, 102, 99, 101), (101, 105, 100, 103),
         (103, 104, 101, 102), (102, 103, 101, 102)]
BREAK = (102, 109, 102, 108)
GAP = (108, 112, 107, 111)          # low 107 is above candle 5's high of 103: gap 103-107


@pytest.mark.parametrize("mirror", [False, True])
def test_pullback_into_gap_hits_target(mirror):
    df = day([*SWING, BREAK, GAP, (111, 111, 106, 108), (108, 120, 108, 119)])
    t = bos_fvg(flip(df) if mirror else df, P)
    assert len(t) == 1
    r = t.iloc[0]
    assert r.entry_time.time() == dt.time(10, 5)
    assert (r.side, r.entry, r.stop) == ((-1, 93, 97.25) if mirror else (1, 107, 102.75))
    assert r.reason == "target" and r.points == 6.5     # 1.5 x 4.25, to the nearest tick


def test_no_pullback_no_trade():
    assert bos_fvg(day([*SWING, BREAK, GAP], fill=111), P).empty


def test_exact_touch_is_not_a_fill():
    assert bos_fvg(day([*SWING, BREAK, GAP, (111, 111, 107, 111)], fill=111), P).empty


def test_gap_without_break_of_structure_is_ignored():
    df = day([(100, 101, 99, 100), (100, 106, 100, 105), (105, 109, 104, 108),
              (108, 108, 103, 104)], fill=104)
    assert bos_fvg(df, P).empty


def test_target_in_the_fill_bar_does_not_count_but_stop_does():
    r = bos_fvg(day([*SWING, BREAK, GAP, (111, 130, 106, 108)], fill=108), P).iloc[0]
    assert r.reason == "time"
    r = bos_fvg(day([*SWING, BREAK, GAP, (111, 130, 102, 108)], fill=108), P).iloc[0]
    assert r.reason == "stop" and r.points == -4.25
