"""python backtest.py data/MES.txt        (NinjaTrader export)
python backtest.py data/MES.csv        (time,open,high,low,close,volume)"""
import argparse
from dataclasses import replace
from orb.account import LIVE_ANY, LIVE_CAP, SIM, monte_carlo, play
from orb.data import load_csv, load_ninjatrader, wrong_clock_months
from orb.stats import coin_flip_p, summary
from orb.strategy import Params, run, sessions


def show(title, trades, fees):
    if trades.empty:
        return print(f"\n{title}: no trades")
    s = summary(trades, fees=fees)
    print(f"\n{title}  (1 MES contract, after fees and slippage)")
    print(f"  trades {s['trades']}   win rate {s['win_rate']:.0%}   "
          f"avg win ${s['avg_win']:.0f}   avg loss ${s['avg_loss']:.0f}")
    print(f"  per trade ${s['per_trade']:.2f}  (95% range ${s['ci'][0]:.2f} to ${s['ci'][1]:.2f})   "
          f"total ${s['total']:.0f}   profit factor {s['profit_factor']:.2f}")
    print(f"  average risk ${s['avg_risk']:.0f}   longest losing streak {s['losing_streak']}")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("file")
    ap.add_argument("--tz", default="UTC", help="time zone of the file")
    ap.add_argument("--minutes", type=int, default=1, choices=(1, 5), help="bar size in the file")
    ap.add_argument("--stop", default="range", choices=("range", "retest"))
    ap.add_argument("--target", default="1.5", help="multiple of risk, or none")
    ap.add_argument("--fees", type=float, default=2.0, help="round trip, per contract")
    ap.add_argument("--force", action="store_true", help="run even if the time zone looks wrong")
    a = ap.parse_args()

    load = load_csv if a.file.lower().endswith(".csv") else load_ninjatrader
    df = load(a.file, tz=a.tz, minutes=a.minutes)
    bad = wrong_clock_months(df)
    if bad and not a.force:
        raise SystemExit(f"Activity does not jump at 9:30 ET in: {', '.join(bad)}. "
                         "The time zone is probably wrong. Try --tz America/New_York or "
                         "--tz America/Chicago, or --force to run anyway.")
    p = Params(stop=a.stop, target_r=None if a.target == "none" else float(a.target))
    days = [s[0] for s in sessions(df)]
    if len(days) < 2:
        raise SystemExit("Not enough full trading days in this file.")
    trades = run(df, p)
    print(f"{len(days)} full days, {days[0]} to {days[-1]}   stop={p.stop} target={a.target}")
    if trades.empty:
        raise SystemExit("No trades.")
    if len(trades) < 100:
        print(f"WARNING: only {len(trades)} trades. Too few to trust.")
    show("ALL DATA", trades, a.fees)
    cut = days[int(len(days) * 0.7)]
    show(f"FIRST 70% (before {cut})", trades[trades.date < cut], a.fees)
    show(f"LAST 30% (from {cut})", trades[trades.date >= cut], a.fees)
    print(f"\nCoin-flip test: {coin_flip_p(df, p):.1%} of random-direction runs did as well "
          "(under 5% is encouraging)")

    print("\nYOUR ACCOUNTS")
    for acct in (LIVE_ANY, LIVE_CAP, SIM):
        acct = replace(acct, fees=a.fees)
        r = play(acct, trades.risk, trades.points, trades.worst)
        m = monte_carlo(acct, trades)
        print(f"  {acct.name}\n    history: ends ${r['final']:,.0f}{'  ACCOUNT BLOWN' if r['dead'] else ''}, "
              f"{r['taken']} taken, {r['skipped']} skipped, max drawdown ${r['max_dd']:,.0f}\n"
              f"    2,000 shuffles of 250 trades: blown {m['bust']:.0%}, profitable {m['profit']:.0%}, "
              f"5%/median/95% ${m['p5']:,.0f} / ${m['median']:,.0f} / ${m['p95']:,.0f}")

    print("\nVARIATIONS on the first 70% only (picking the best one here is how people fool themselves)")
    early = df[df.index.date < cut]
    for stop in ("range", "retest"):
        for tgt in (1.0, 1.5, 2.0, None):
            t = run(early, replace(p, stop=stop, target_r=tgt))
            if len(t):
                s = summary(t, fees=a.fees)
                print(f"  stop={stop:<6} target={str(tgt):<4} trades {s['trades']:>4}  "
                      f"win {s['win_rate']:>4.0%}  per trade ${s['per_trade']:>7.2f}  PF {s['profit_factor']:.2f}")


if __name__ == "__main__":
    main()
