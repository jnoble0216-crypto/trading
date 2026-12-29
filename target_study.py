"""python target_study.py      which target suits the ORB retest?

Tries every target with both stops on every market. The choice is made on the S&P before
2024-08-07 only; the other six markets are the check."""
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from pathlib import Path
import pandas as pd
from edge_study import CUT, MARKETS, tstat
from orb.context import shift_open
from orb.data import load_csv
from orb.strategy import Params, find_signal, sessions, simulate

TARGETS = {"1R": 1.0, "1.5R": 1.5, "2R": 2.0, "3R": 3.0, "4R": 4.0, "6R": 6.0,
           "close of day": None, "next key level": "level"}
STOPS = {"far side of range": "range", "past the retest": "retest"}


def build(m):
    f = Path(f"results/targets_{m}.pkl")
    if f.exists():
        return m, pd.read_pickle(f)
    _, cost, tick, local = MARKETS[m]
    df = load_csv(f"data/{m}_histdata_1m.csv")
    df = shift_open(df, *local) if local else df
    rows, prev = [], None
    for date, day, five, hi, lo in sessions(df):
        if prev is not None:
            i = df.index.searchsorted(day.index[0])
            night = df.iloc[df.index.searchsorted(day.index[0] - pd.Timedelta(hours=15.5)):i]
            highs, lows = [prev.high.max(), night.high.max()], [prev.low.min(), night.low.min()]
            for sname, stop in STOPS.items():
                p = Params(stop=stop, tick=tick, slip_ticks=0)
                sig = find_signal(five, hi, lo, p)
                if not sig:
                    continue
                entry = day.open[day.index >= sig[0]].iloc[0]
                side, risk = sig[1], sig[1] * (entry - sig[2])
                if risk <= 0:
                    continue
                # The nearest of yesterday's and the overnight levels at least 1R away.
                level = min((side * (x - entry) / risk for x in (highs if side == 1 else lows)
                             if side * (x - entry) >= risk), default=None)
                for tname, r in TARGETS.items():
                    x = simulate(day, *sig, replace(p, target_r=level if r == "level" else r))
                    if x:
                        rows.append((date, sname, tname, x["points"] / risk, (x["points"] - cost) / risk,
                                     x["reason"], risk))
        prev = day
    t = pd.DataFrame(rows, columns=["date", "stop", "target", "gross", "net", "reason", "risk"])
    t.to_pickle(f)
    return m, t


def main():
    with ProcessPoolExecutor(3) as ex:
        T = dict(ex.map(build, MARKETS))
    rows = []
    for stop in STOPS:
        for target in TARGETS:
            q = {m: t[(t.stop == stop) & (t.target == target)] for m, t in T.items()}
            s = {m: x.set_index("date").net for m, x in q.items()}
            old = s["SPX"][s["SPX"].index < CUT]
            a, ta, _ = tstat([old])
            b, tb, _ = tstat([v for m, v in s.items() if m != "SPX"])
            new = pd.concat([x for m, x in q.items() if m != "SPX"])
            rows.append(dict(stop=stop, target=target, spx_old=a, t=ta, spx_win=(old > 0).mean(),
                             unseen=b, t_unseen=tb, unseen_win=(new.net > 0).mean(), before_costs=new.gross.mean(),
                             **{MARKETS[m][0]: v.mean() for m, v in s.items()}))
    R = pd.DataFrame(rows).sort_values("spx_old", ascending=False)
    R.to_pickle("results/target_table.pkl")
    pd.set_option("display.width", 250, "display.max_columns", 30)
    print("Average result per trade in R, after costs, best on the older S&P first")
    print(R.round(3).to_string(index=False))


if __name__ == "__main__":
    main()
