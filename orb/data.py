"""Load price bars and convert them to US Eastern time, indexed by bar START."""
import pandas as pd

ET = "America/New_York"
COLS = ["open", "high", "low", "close", "volume"]


def load_ninjatrader(path, tz="UTC", stamp="end", minutes=1):
    """NinjaTrader export: 'yyyyMMdd HHmmss;open;high;low;close;volume'.

    NinjaTrader stamps a minute bar with the time it ENDS, so it is shifted back
    to its start. `tz` is the time zone of the file.
    """
    df = pd.read_csv(path, sep=";", header=None, names=["t"] + COLS)
    idx = pd.DatetimeIndex(pd.to_datetime(df.pop("t"), format="%Y%m%d %H%M%S"))
    idx = idx.tz_localize(tz, ambiguous="NaT", nonexistent="NaT")
    return _finish(df, idx, stamp, minutes)


def load_csv(path, tz="UTC", stamp="start", minutes=1):
    """CSV with a header: time,open,high,low,close,volume."""
    df = pd.read_csv(path)
    df.columns = [c.strip().lower() for c in df.columns]
    idx = pd.DatetimeIndex(pd.to_datetime(df.pop("time")))
    if idx.tz is None:
        idx = idx.tz_localize(tz, ambiguous="NaT", nonexistent="NaT")
    return _finish(df[COLS], idx, stamp, minutes)


def _finish(df, idx, stamp, minutes):
    if stamp == "end":
        idx = idx - pd.Timedelta(minutes=minutes)
    df = df.astype(float)
    df.index = idx.tz_convert(ET)
    df = df[df.index.notna()].sort_index()
    df = df[~df.index.duplicated()]
    bad = (df.high < df[["open", "close", "low"]].max(axis=1)) | (
        df.low > df[["open", "close"]].min(axis=1))
    if bad.any():
        raise ValueError(f"{bad.sum()} bars have impossible prices, first at {df.index[bad][0]}")
    return df


def wrong_clock_months(df):
    """Months where activity does not jump most at 9:30 ET, when US stocks open.

    Compares 9:30 with one hour either side, month by month, since a daylight saving
    mistake spoils only part of a year. Uses volume, or bar size if there is none.
    Medians, so that 8:30 news days do not mislead it.
    """
    act = df.volume if df.volume.sum() > 0 else df.high - df.low
    m = df.index.hour * 60 + df.index.minute
    bad = []
    for month, g in act.groupby(df.index.strftime("%Y-%m")):
        mm = m[df.index.get_indexer(g.index)]
        jump = {}
        for t in (510, 570, 630):
            before, after = g[(mm >= t - 10) & (mm < t)], g[(mm >= t) & (mm < t + 10)]
            if len(before) and len(after):
                jump[t] = after.median() / max(before.median(), 1e-9)
        if jump and max(jump, key=jump.get) != 570:
            bad.append(month)
    return bad
