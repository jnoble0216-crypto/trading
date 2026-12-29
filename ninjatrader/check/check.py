"""python ninjatrader/check/check.py      needs mono-mcs, and data/NSXUSD_histdata_1m.csv

Compiles the NinjaTrader strategy against a stand-in and compares its entries with Python's."""
import subprocess
import sys
import tempfile
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from orb.data import load_csv
from orb.strategy import Params, find_signal, sessions

tmp = Path(tempfile.mkdtemp())
exe = tmp / "check.exe"
# NinjaTrader runs on Windows, which names this time zone differently from Linux.
code = (ROOT / "ninjatrader/OrbRetest15.cs").read_text()
assert code.count('"Eastern Standard Time"') == 1
(tmp / "Orb.cs").write_text(code.replace("Eastern Standard Time", "America/New_York"))
subprocess.run(["mcs", "-r:System.ComponentModel.DataAnnotations", f"-out:{exe}",
                str(tmp / "Orb.cs"), str(ROOT / "ninjatrader/check/Stub.cs")], check=True)
df = load_csv(ROOT / "data/NSXUSD_histdata_1m.csv")
df = df[df.index >= "2024-01-01"]
want, bars = {}, []
for date, day, five, hi, lo in sessions(df):
    b = day.resample("5min").agg(dict(open="first", high="max", low="min", close="last")).dropna()
    b.index = (b.index + pd.Timedelta("5min")).tz_convert("UTC").tz_localize(None)   # stamped at bar end
    bars.append(b)
    sig = find_signal(five, hi, lo, Params())
    if sig:
        t = sig[0].tz_convert("UTC").strftime("%Y-%m-%d %H:%M")
        want[t] = (sig[1], sig[2], b.close[pd.Timestamp(t)])
pd.concat(bars).to_csv(tmp / "bars.csv", header=False, date_format="%Y-%m-%d %H:%M")


def go(risk=1e9, account="Sim101", instrument="MNQ", cash=100000, mode="realtime"):
    out = subprocess.run(["mono", exe, tmp / "bars.csv", f"{risk:.0f}", account, instrument, str(cash), mode],
                         capture_output=True, text=True, check=True).stdout
    return {x[0]: (int(x[1]), float(x[3]), float(x[4]), int(x[2])) for x in (l.split(",") for l in out.splitlines())}


got = go(cash=1e12)
assert got.keys() == want.keys(), (len(got), len(want), sorted(got.keys() ^ want.keys())[:10])
for t, (side, stop, close) in want.items():
    g = got[t]
    assert g[0] == side and abs(g[1] - stop) < 1e-6 and g[3] == 1
    assert abs(g[2] - (close + 2 * (close - stop))) <= 0.126, (t, g, close, stop)
print(f"{len(got)} entries match Python: same time, side, stop, and a 2R target, one contract each")
small = go(risk=250)
assert small.keys() == {t for t, (s, stop, c) in want.items() if abs(c - stop) * 2 <= 250}
print(f"$250 risk limit: {len(small)} taken, {len(got) - len(small)} skipped")
assert not go(account="Live") and not go(instrument="ES") and not go(cash=98000)
print("Refuses a live account, the wrong instrument, and trades at the $98,000 floor")
