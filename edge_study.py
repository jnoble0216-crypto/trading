"""python edge_study.py            build day tables for every market in data/, then report

Ideas are chosen on the S&P before 2024-08-07 only, and then checked on markets that had
never been looked at. Results are averaged by date first, because markets move together."""
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import numpy as np
import pandas as pd
from orb.context import day_table, shift_open
from orb.data import load_csv

# cost: round trip in price units for the micro contract (fees plus a tick each way), estimated
MARKETS = {"SPX": ("S&P 500", 0.9, 0.25, None), "NSXUSD": ("Nasdaq 100", 1.5, 0.25, None),
           "XAUUSD": ("Gold", 0.4, 0.1, None), "WTIUSD": ("Oil", 0.04, 0.01, None),
           "EURUSD": ("Euro", 0.00026, 0.00005, None),
           "GRXEUR": ("DAX", 3.0, 1.0, ("Europe/Berlin", "9h")),
           "UKXGBP": ("FTSE 100", 1.5, 0.5, ("Europe/London", "8h"))}
CUT = pd.Timestamp("2024-08-07").date()


def build(m):
    f = Path(f"results/days_{m}.pkl")
    if not f.exists():
        _, cost, tick, local = MARKETS[m]
        df = load_csv(f"data/{m}_histdata_1m.csv")
        day_table(shift_open(df, *local) if local else df, cost, tick).to_pickle(f)
    return m, pd.read_pickle(f)


def scores(t):
    """Per-day score of each idea. Above zero means it helped."""
    out, tr = {}, t[t.side.notna()]
    for c in [c for c in t if c.startswith("s_")]:
        for w in ("ret15", "ret30"):
            x = t[t[c] != 0]
            out[c[2:], w] = pd.Series((x[c] * np.sign(x[w])).to_numpy(float), index=x.date)
    for c in [c for c in t if c[:2] in ("s_", "c_")]:
        x = tr[tr[c] != 0]
        out[c[2:], "orb"] = pd.Series((x[c] * x.side * (x.net - tr.net.mean())).to_numpy(float), index=x.date)
    for c in ("clear_road", "early", "narrow", "wide"):
        v = tr[c].astype(float)
        out[c, "orb"] = pd.Series(((v - v.mean()) * (tr.net - tr.net.mean()) / v.var()).to_numpy(), index=tr.date)
    return out


def tstat(parts):
    x = pd.concat(parts).groupby(level=0).mean()
    return x.mean(), x.mean() / (x.std() / len(x) ** 0.5), len(x)


def main():
    Path("results").mkdir(exist_ok=True)
    with ProcessPoolExecutor(3) as ex:
        T = dict(ex.map(build, MARKETS))
    print("YOUR ORB RETEST AT 2R")
    for m, t in T.items():
        tr = t[t.side.notna()]
        print(f"  {MARKETS[m][0]:<11} days {len(t)}  trades {len(tr)}  win {(tr.net > 0).mean():.1%}  "
              f"hit 2R {(tr.reason == 'target').mean():.1%}  R per trade before costs {tr.gross.mean():+.3f}  "
              f"after {tr.net.mean():+.3f}")
    S = {m: scores(t) for m, t in T.items()}
    old = scores(T["SPX"][T["SPX"].date < CUT])
    new = [m for m in MARKETS if m != "SPX"]
    rows = []
    for k in old:
        a, ta, n = tstat([old[k]])
        b, tb, nb = tstat([S[m][k] for m in new])
        rows.append(dict(idea=k[0], predicts=k[1], spx=a, t=ta, n=n, unseen=b, t_unseen=tb,
                         agree=sum(np.sign(S[m][k].mean()) == np.sign(a) for m in new)))
    R = pd.DataFrame(rows).sort_values("t", key=abs, ascending=False)
    pd.set_option("display.width", 200)
    print(f"\n{len(R)} IDEAS, strongest on the older S&P first. By luck alone about {len(R) * .05:.0f} pass |t|>2.")
    print(R.head(25).round(3).to_string(index=False))
    print("\nSTRONGEST ON UNSEEN MARKETS")
    print(R.sort_values("t_unseen", key=abs, ascending=False).head(12).round(3).to_string(index=False))
    L = pd.DataFrame([(m, d, *x) for m, t in T.items() for d, ls in zip(t.date, t.levels) for x in ls],
                     columns=["market", "date", "kind", "dist", "hit30", "mirror30", "hit", "mirror"])
    L.to_pickle("results/levels.pkl")
    print("\nDO LEVELS PULL PRICE? Share reached, against the same distance the other way")
    for name, q in (("S&P", L[L.market == "SPX"]), ("unseen", L[L.market != "SPX"])):
        g = q.groupby("kind").agg(n=("hit", "size"), dist=("dist", "median"), hit30=("hit30", "mean"),
                                  mirror30=("mirror30", "mean"), day=("hit", "mean"), mirror=("mirror", "mean"))
        for a, b, c in (("hit30", "mirror30", "t30"), ("hit", "mirror", "tday")):
            g[c] = [(lambda x: x.mean() / (x.std() / len(x) ** .5))(
                (z[a].astype(float) - z[b]).groupby(z.date).mean()) for _, z in q.groupby("kind")]
        print(name, g.round(3).to_string(), sep="\n")
    R.to_pickle("results/ideas.pkl")


if __name__ == "__main__":
    main()
