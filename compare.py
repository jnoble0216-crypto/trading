"""python compare.py data/SPX_histdata_1m.csv                   older 70% only
python compare.py data/SPX_histdata_1m.csv --final momentum  newest 30%, one idea, once"""
import argparse
from orb.account import LIVE_ANY, SIM, monte_carlo, play
from orb.data import load_csv, wrong_clock_months
from orb.others import ALL
from orb.stats import summary
from orb.strategy import sessions


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("file")
    ap.add_argument("--final", choices=ALL)
    ap.add_argument("--only", choices=ALL, help="test one idea on the older 70%%")
    a = ap.parse_args()
    df = load_csv(a.file)
    if wrong_clock_months(df):
        raise SystemExit("The clock in this file looks wrong.")
    days = [s[0] for s in sessions(df)]
    cut = days[int(len(days) * 0.7)]
    print("NEWEST 30%, from" if a.final else "OLDER 70%, before", cut)
    for name in [a.final or a.only] if a.final or a.only else ALL:
        t = ALL[name](df if a.final else df[df.index.date < cut])
        if a.final:
            t = t[t.date >= cut]
        s = summary(t)
        net = t.points * 5 - 2
        print(f"\n{name}: {s['trades']} trades, win {s['win_rate']:.0%}, avg win ${s['avg_win']:.0f}, "
              f"avg loss ${s['avg_loss']:.0f}, profit factor {s['profit_factor']:.2f}\n"
              f"  per trade ${s['per_trade']:.2f} (95% range ${s['ci'][0]:.2f} to ${s['ci'][1]:.2f}), "
              f"total ${s['total']:.0f}, worst drop ${(net.cumsum().cummax() - net.cumsum()).max():.0f}, "
              f"typical risk ${t.risk.median() * 5:.0f}, losing streak {s['losing_streak']}")
        print("  by year", net.groupby([d.year for d in t.date]).sum().round().astype(int).to_dict())
        for acct in (LIVE_ANY, SIM):
            r, m = play(acct, t.risk, t.points, t.worst), monte_carlo(acct, t)
            print(f"  {acct.name}: ends ${r['final']:,.0f}{' BLOWN' if r['dead'] else ''} "
                  f"({r['taken']} taken, {r['skipped']} skipped); shuffled: blown {m['bust']:.0%}, "
                  f"profitable {m['profit']:.0%}")


if __name__ == "__main__":
    main()
