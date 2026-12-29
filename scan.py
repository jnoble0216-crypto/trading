"""Run after the close: python scan.py"""
import pandas as pd

from data import load
from strategy import EMAS, TOP_SHARE, find_cup, momentum_rank, qqq_filter

RECENT = 5  # also show breakouts from the last few days that are still holding


def main():
    qqq, stocks, failed = load()
    today, price = qqq.index[-1], qqq.close.iloc[-1]
    print(f"QQQ {price:.2f} at the close on {today.date()}")
    for n in (*EMAS, 200):
        e = qqq.close.ewm(span=n, adjust=False).mean().iloc[-1]
        note = "" if n in EMAS else "  (information only)"
        print(f"  {'above' if price > e else 'BELOW'} {n:>3} EMA {e:8.2f}  {price / e - 1:+.2%}{note}")
    on = qqq_filter(qqq.close).iloc[-1]
    print(f"QQQ rule: {'ON, calls allowed' if on else 'OFF, no new calls'}\n")

    closes = pd.DataFrame({s: f.close for s, f in stocks.items()}).reindex(qqq.index)
    rank = momentum_rank(closes).iloc[-1]
    rows, stale = [], []
    for s, f in stocks.items():
        if f.index[-1] != today:
            stale.append(s)
            continue
        if not rank[s] > 1 - TOP_SHARE:
            continue
        c, v = f.close.to_numpy(), f.volume.to_numpy()
        for ago in range(RECENT + 1):
            cup = find_cup(c, v, len(c) - 1 - ago)
            if cup and (ago == 0 or (cup["state"] != "forming" and c[-1] > cup["rim"])):
                rows.append({"symbol": s, "status": cup["state"], "days ago": ago, "close": c[-1],
                             "rim": cup["rim"], "vs rim": f"{c[-1] / cup['rim'] - 1:+.1%}",
                             "depth": f"{cup['depth']:.0%}", "cup days": cup["days"],
                             "volume": f"{cup['volume_x']:.1f}x",
                             "1m": f"{c[-1] / c[-22] - 1:+.0%}", "3m": f"{c[-1] / c[-64] - 1:+.0%}",
                             "rank": f"{rank[s]:.0%}"})
                break
    if rows:
        order = {"breakout": 0, "weak breakout": 1, "forming": 2}
        rows.sort(key=lambda r: (order[r["status"]], r["days ago"], r["symbol"]))
        print(pd.DataFrame(rows).round(2).to_string(index=False))
    else:
        print("No cups among the strongest stocks today.")
    print("\nOnly 'breakout' at 0 days ago is a new signal. Check the earnings date and the"
          "\noption's bid/ask spread yourself: this scanner doesn't have either.")
    if failed or stale:
        print("Skipped, no usable data:", " ".join(failed + stale))


if __name__ == "__main__":
    main()
