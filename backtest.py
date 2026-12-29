"""python backtest.py  -> results on the stocks, and on modelled calls."""
import argparse

import numpy as np
import pandas as pd

from data import ROOT, load
from strategy import (DELTA, DTE, EXIT_DTE, SHORT_DELTA, TOP_SHARE, call_price, find_cup, momentum_rank,
                      qqq_filter, strike_for_delta)

HOLD = round((DTE - EXIT_DTE) * 252 / 365)  # trading days


def option_return(s0, s1, days, vol, iv_x, cost, short_delta=None):
    """Return on the premium paid. With short_delta, a call spread. Costs hit each leg."""
    iv = max(vol * iv_x, 0.10)

    def leg(delta):
        k = strike_for_delta(s0, DTE / 365, iv, delta)
        return call_price(s0, k, DTE / 365, iv), call_price(s1, k, (DTE - days) / 365, iv)

    buy, sell = leg(DELTA)
    paid, got = buy * (1 + cost), sell * (1 - cost)
    if short_delta:
        buy, sell = leg(short_delta)
        paid -= buy * (1 - cost)
        got -= sell * (1 + cost)
    return max(got, 0.0) / paid - 1


def collect(qqq, stocks, iv_x, cost):
    """Every volume-confirmed breakout, tagged with whether each filter passed."""
    opens = pd.DataFrame({s: f.open for s, f in stocks.items()}).reindex(qqq.index)
    closes = pd.DataFrame({s: f.close for s, f in stocks.items()}).reindex(qqq.index)
    on, rank = qqq_filter(qqq.close), momentum_rank(closes)
    # Average stock, bought at the next open and held for the full period.
    market = (opens.shift(-1 - HOLD) / opens.shift(-1) - 1).mean(axis=1)
    out = []
    for s, f in stocks.items():
        o, c, v = (f[k].to_numpy() for k in ("open", "close", "volume"))
        vol = np.log(f.close).diff().rolling(60).std().to_numpy() * np.sqrt(252)
        for t in range(200, len(c) - HOLD - 1):
            if c[t] <= c[t - 35:t].max():
                continue
            cup = find_cup(c, v, t)
            if not cup or cup["state"] != "breakout":
                continue
            entry, last = t + 1, t + 1 + HOLD
            exit_ = next((i + 1 for i in range(entry, last) if c[i] < cup["rim"]), last)
            day = f.index[t]
            held = (f.index[exit_] - f.index[entry]).days
            full = (f.index[last] - f.index[entry]).days

            def option(end, days, short=None):
                return option_return(o[entry], o[end], days, vol[t], iv_x, cost, short)

            out.append({
                "symbol": s, "signal": day, "entry": f.index[entry], "exit": f.index[exit_],
                "qqq_on": bool(on[day]), "strong": bool(rank.at[day, s] > 1 - TOP_SHARE),
                "stock": o[exit_] / o[entry] - 1,
                "hold": o[last] / o[entry] - 1,
                "hold_vs_market": o[last] / o[entry] - 1 - market[day],
                "option": option(exit_, held),
                "spread": option(exit_, held, SHORT_DELTA),
                "option_hold": option(last, full),
                "spread_hold": option(last, full, SHORT_DELTA)})
    return pd.DataFrame(out).sort_values("signal").reset_index(drop=True)


def interval(x, months, reps=4000):
    """95% range for the mean, resampling whole months since trades cluster."""
    g = x.groupby(months).agg(["sum", "count"]).to_numpy()
    pick = np.random.default_rng(0).integers(0, len(g), (reps, len(g)))
    means = g[pick, 0].sum(1) / g[pick, 1].sum(1)
    return np.percentile(means, [2.5, 97.5])


def line(name, t, col):
    if len(t) < 2:
        return f"{name:<34}{len(t):>5}  too few trades"
    x = t[col]
    lo, hi = interval(x, t.signal.dt.to_period("M"))
    return (f"{name:<34}{len(x):>5}{x.mean():>9.1%}{x.median():>9.1%}{(x > 0).mean():>7.0%}"
            f"   {lo:+.1%} to {hi:+.1%}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--iv", type=float, default=1.10, help="implied vol / 60-day realised vol")
    ap.add_argument("--cost", type=float, default=0.03, help="cost per side, share of premium")
    a = ap.parse_args()
    qqq, stocks, failed = load()
    t = collect(qqq, stocks, a.iv, a.cost)
    full = t[t.qqq_on & t.strong]
    head = f"{'':<34}{'n':>5}{'mean':>9}{'median':>9}{'win':>7}   95% range of mean"
    print(f"{len(stocks)} stocks, signals {t.signal.min().date()} to {t.signal.max().date()}\n")
    sets = [("Cup breakout only", t), ("+ QQQ rule", t[t.qqq_on]), ("+ strong stock", t[t.strong]),
            ("Full strategy", full), ("Cup, QQQ rule off", t[~t.qqq_on])]
    for title, col in ((f"Stock, held {HOLD} trading days", "hold"),
                       ("Same, minus the average stock over the same days", "hold_vs_market"),
                       ("Stock, with the exit below the rim", "stock"),
                       (f"Modelled call (iv x{a.iv}, cost {a.cost:.0%} a side), same exits", "option"),
                       ("Modelled call spread, same exits", "spread"),
                       ("Modelled call, no early exit", "option_hold"),
                       ("Modelled call spread, no early exit", "spread_hold")):
        print(title, head, *(line(n, x, col) for n, x in sets), "", sep="\n")
    better = full.spread - full.option
    lo, hi = interval(better, full.signal.dt.to_period("M"))
    print(f"Spread minus call, same trades: {better.mean():+.1%} (95% range {lo:+.1%} to {hi:+.1%})\n")
    print("Full strategy by year, mean return")
    years = full.groupby(full.signal.dt.year)
    print(years[["option", "spread"]].mean().round(3).assign(trades=years.size()).to_string())
    full.to_csv(ROOT / "data" / "trades.csv", index=False)
    print("\nFull-strategy trades saved to data/trades.csv")
    if failed:
        print("Skipped, no usable data:", " ".join(failed))


if __name__ == "__main__":
    main()
