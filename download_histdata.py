"""Download free 1-minute prices from HistData.com. The S&P 500 (SPXUSD) by default.

python download_histdata.py 2019 2026
python download_histdata.py 2019 2026 nsxusd      Nasdaq 100; also xauusd, wtiusd, eurusd,
                                                  grxeur (DAX), ukxgbp (FTSE 100)

Not MES futures: a CFD tracking the same index. Levels differ from futures by a
slowly changing gap, but moves within a day are close. There is no volume.
Zips are kept in data/histdata/, so a second run only fetches what is missing.
Finished years come as one file, the current year as one file per month.
"""
import datetime as dt
import http.cookiejar
import io
import re
import sys
import time
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path
import pandas as pd

PAGE = "https://www.histdata.com/download-free-forex-historical-data/?/ascii/1-minute-bar-quotes/"
CACHE = Path("data/histdata")


def fetch(period, symbol):
    """period: '2023' or '2026/3'."""
    f = CACHE / f"{'' if symbol == 'spxusd' else symbol + '-'}{period.replace('/', '-')}.zip"
    url = f"{PAGE}{symbol}/{period}"
    if f.exists():
        return f
    web = urllib.request.build_opener(
        urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
    web.addheaders = [("User-Agent", "Mozilla/5.0"), ("Referer", url)]
    page = web.open(url, timeout=40).read().decode("utf8", "replace")
    form = re.search(r'<form id="file_down".*?</form>', page, re.S)
    if not form:
        return None
    fields = dict(re.findall(r'name="(\w+)" id="\w+" value="([^"]*)"', form.group()))
    body = web.open("https://www.histdata.com/get.php",
                    urllib.parse.urlencode(fields).encode(), timeout=90).read()
    if not zipfile.is_zipfile(io.BytesIO(body)):
        return None
    f.write_bytes(body)
    time.sleep(2)
    return f


def read(f):
    with zipfile.ZipFile(f) as z:
        name = next(n for n in z.namelist() if n.lower().endswith(".csv"))
        df = pd.read_csv(z.open(name), sep=";", header=None,
                         names=["time", "open", "high", "low", "close", "volume"])
    # HistData documents EST all year, but these files run 5 hours behind LONDON, so
    # they are an hour off EST from late March to late October. Compared bar by bar
    # with ES futures for 2024-2026, and with the 9:30 jump in activity before that.
    t = pd.to_datetime(df.time, format="%Y%m%d %H%M%S") + pd.Timedelta(hours=5)
    df["time"] = t.dt.tz_localize("Europe/London", ambiguous="NaT", nonexistent="NaT").dt.tz_convert("UTC")
    df = df.dropna(subset="time")
    return df


def main():
    CACHE.mkdir(parents=True, exist_ok=True)
    symbol = sys.argv[3].lower() if len(sys.argv) > 3 else "spxusd"
    parts, this_year = [], dt.date.today().year
    for y in range(int(sys.argv[1]), int(sys.argv[2]) + 1):
        for period in [str(y)] if y < this_year else [f"{y}/{m}" for m in range(1, 13)]:
            f = fetch(period, symbol)
            if f is None:
                print(period, "not available", flush=True)
                continue
            parts.append(read(f))
            print(period, len(parts[-1]), "bars", flush=True)
    df = pd.concat(parts)
    name = "SPX" if symbol == "spxusd" else symbol.upper()
    df.to_csv(f"data/{name}_histdata_1m.csv", index=False)
    print(len(df), "bars", df.time.min(), "to", df.time.max())


if __name__ == "__main__":
    main()
