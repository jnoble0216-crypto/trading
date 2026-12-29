"""Daily prices from Yahoo (split-adjusted), cached in data/ for the day."""
import json
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, time as clock
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd

ROOT = Path(__file__).parent
NY = ZoneInfo("America/New_York")
URL = "https://query1.finance.yahoo.com/v8/finance/chart/{}?range=10y&interval=1d"


def parse(raw: dict, now: datetime) -> pd.DataFrame:
    r = raw["chart"]["result"][0]
    q = r["indicators"]["quote"][0]
    days = pd.to_datetime(r["timestamp"], unit="s", utc=True).tz_convert(NY)
    df = pd.DataFrame({k: q[k] for k in ("open", "close", "volume")},
                      index=pd.DatetimeIndex(days.date), dtype=float)
    df = df[~df.index.duplicated(keep="last")].dropna()
    # Today's bar isn't a real close until the market has shut.
    if len(df) and df.index[-1].date() == now.date() and now.time() < clock(16, 15):
        df = df.iloc[:-1]
    return df


def fetch(symbol: str):
    now = datetime.now(NY)
    session = "closed" if now.time() >= clock(16, 15) else "open"
    path = ROOT / "data" / f"{now.date()}-{session}" / f"{symbol}.json"
    if not path.exists():
        for attempt in range(4):
            try:
                req = urllib.request.Request(URL.format(symbol), headers={"User-Agent": "Mozilla/5.0"})
                body = urllib.request.urlopen(req, timeout=30).read()
                break
            except urllib.error.HTTPError as e:
                if e.code == 404 or attempt == 3:
                    return None
            except OSError:
                if attempt == 3:
                    return None
            time.sleep(2 ** attempt)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(body)
    try:
        return parse(json.loads(path.read_text()), now)
    except (KeyError, TypeError, IndexError):
        return None


def load():
    """Returns (QQQ frame, {symbol: frame}, [symbols that failed])."""
    symbols = (ROOT / "universe.txt").read_text().split()
    qqq = fetch("QQQ")
    if qqq is None:
        raise SystemExit("Could not download QQQ from Yahoo. Try again in a few minutes.")
    with ThreadPoolExecutor(6) as pool:
        frames = dict(zip(symbols, pool.map(fetch, symbols)))
    failed = [s for s, f in frames.items() if f is None or len(f) < 200]
    # Keep every stock on QQQ's calendar so "21 days ago" means the same for all.
    stocks = {s: f[f.index.isin(qqq.index)] for s, f in frames.items() if s not in failed}
    return qqq, stocks, failed
