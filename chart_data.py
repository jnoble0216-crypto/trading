"""python chart_data.py data/SPX_histdata_1m.csv results/charts.json

Runs every strategy over the whole file and saves yearly and monthly results."""
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import pandas as pd
from orb.data import load_csv
from orb.others import ALL
from orb.stats import summary
from orb.strategy import run

IDEAS = dict(orb=run, **ALL)


def one(args):
    name, path = args
    t = IDEAS[name](load_csv(path))
    net = t.points * 5 - 2
    when = pd.to_datetime(t.date)
    cum = net.cumsum()
    s = summary(t)
    year = net.groupby(when.dt.year)
    return name, dict(
        trades=s["trades"], win=round(s["win_rate"], 3), total=round(s["total"]),
        per_trade=round(s["per_trade"], 2), pf=round(s["profit_factor"], 2),
        drop=round(max((cum.cummax().clip(lower=0) - cum).max(), 0)),
        before_fees=round((t.points * 5).mean(), 2), risk=round(t.risk.median() * 5),
        years={int(k): [round(v), int(n)] for k, v, n in zip(year.sum().index, year.sum(), year.size())},
        months={k: round(v) for k, v in cum.groupby(when.dt.strftime("%Y-%m")).last().items()})


if __name__ == "__main__":
    with ProcessPoolExecutor(3) as ex:
        out = dict(ex.map(one, [(n, sys.argv[1]) for n in IDEAS]))
    Path(sys.argv[2]).parent.mkdir(exist_ok=True)
    Path(sys.argv[2]).write_text(json.dumps(out))
    for k, v in out.items():
        print(k, {a: b for a, b in v.items() if a != "months"})
