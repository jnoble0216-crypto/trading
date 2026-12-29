"""The rules. Every function uses only data up to and including day t."""
import math
from statistics import NormalDist

import numpy as np
import pandas as pd

EMAS = (8, 21, 50)
MOMENTUM_DAYS = (21, 63)      # about 1 and 3 months
TOP_SHARE = 0.20              # "popular" = top 20% of the universe
CUP_MIN, CUP_MAX = 35, 130    # trading days from left rim to now (7 to 26 weeks)
DEPTH_MIN, DEPTH_MAX = 0.12, 0.30
MIN_LOW_SHARE = 0.20          # share of days in the cup's lowest third (rejects V shapes)
VOLUME_X = 1.3                # breakout volume vs the prior 50-day average
NEAR_RIM = 0.05               # "forming" = within 5% of the rim

DTE, EXIT_DTE = 60, 21        # buy 60 days out, sell with 21 days left
DELTA = 0.65
SHORT_DELTA = 0.30            # the call sold in a call spread
RATE = 0.04
N = NormalDist()


def qqq_filter(close: pd.Series) -> pd.Series:
    """True on days QQQ closes above all three EMAs."""
    on = pd.Series(True, index=close.index)
    for n in EMAS:
        on &= close > close.ewm(span=n, adjust=False).mean()
    on.iloc[:200] = False  # let the EMAs settle
    return on


def momentum_rank(closes: pd.DataFrame) -> pd.DataFrame:
    """0..1 rank per day: average of the 1- and 3-month return ranks."""
    ranks = [closes.pct_change(n, fill_method=None).rank(axis=1, pct=True) for n in MOMENTUM_DAYS]
    return (sum(ranks) / len(ranks)).rank(axis=1, pct=True)


def find_cup(close: np.ndarray, volume: np.ndarray, t: int):
    """Describe the cup ending on day t, or return None if there isn't one."""
    if t < CUP_MAX + 20:
        return None
    start = t - CUP_MAX
    rim_i = start + int(np.argmax(close[start:t]))
    rim, age = close[rim_i], t - rim_i
    if age < CUP_MIN or rim < close[rim_i - 20:rim_i].max():
        return None  # too short, or the left side isn't really a high
    if close[t] < rim * (1 - NEAR_RIM):
        return None
    cup = close[rim_i:t]
    low_i = int(np.argmin(cup))
    low = cup[low_i]
    depth = 1 - low / rim
    if not DEPTH_MIN <= depth <= DEPTH_MAX:
        return None
    if not 0.2 <= low_i / age <= 0.8:
        return None  # bottom should sit near the middle
    if np.mean(cup <= low + (rim - low) / 3) < MIN_LOW_SHARE:
        return None  # V shape
    avg_volume = volume[t - 50:t].mean()
    vol_x = volume[t] / avg_volume if avg_volume else 0.0
    if close[t] <= rim:
        state = "forming"
    else:
        state = "breakout" if vol_x >= VOLUME_X else "weak breakout"
    return {"state": state, "rim": float(rim), "depth": float(depth),
            "days": age, "volume_x": float(vol_x)}


def call_price(s, k, years, vol):
    """Black-Scholes call."""
    if years <= 0:
        return max(s - k, 0.0)
    sd = vol * math.sqrt(years)
    d1 = (math.log(s / k) + (RATE + vol * vol / 2) * years) / sd
    return s * N.cdf(d1) - k * math.exp(-RATE * years) * N.cdf(d1 - sd)


def strike_for_delta(s, years, vol, delta=DELTA):
    sd = vol * math.sqrt(years)
    return s * math.exp((RATE + vol * vol / 2) * years - N.inv_cdf(delta) * sd)
