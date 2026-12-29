# trading

Backtester for a 15-minute opening range breakout with retest, for MES.

**Result: no edge found. Do not trade this live.** 2019-01-02 to 2026-11-13, 1,587 trades,
one MES, target 1.5x risk, stop at the far side of the range: -$3,700 after estimated costs
(profit factor 0.95). A coin flip for direction did as well 31% of the time. Before costs it
made about $1.71 a trade; costs are about $4. An earlier 47-day test on MES bars made
money, which the longer test shows was luck.

Prices are an S&P 500 CFD from HistData.com, not MES. Over the four weeks that overlap, its
5-minute moves correlate 0.993 with MES. 58 days in Feb-Jul 2023 are missing their open.

## Other ideas tested
Same data, one MES, after estimated costs. Rules are in `orb/others.py` and `orb/bos_fvg.py`.
The newest 30% (from 2024-08-07) is now used up for `momentum` and `bos_fvg`: do not tune on it.

| Idea | Older 70% | Newest 30% | Verdict |
|---|---|---|---|
| momentum | +$4,602 | -$1,210 | failed the final check |
| last_half | -$5,289 | not run | rejected |
| gap_fade | -$8,330 | not run | rejected |
| bos_fvg (5-minute, 1.5x) | -$9,203 | -$4,205 | rejected |

    python compare.py data/SPX_histdata_1m.csv

## ORB rules
1. High and low of 9:30-9:45 ET.
2. A 5-minute candle closes beyond a line.
3. A later candle touches the line again.
4. That candle or a later one closes back beyond the line, green for a buy, red for a sell.
5. Enter at the next bar. Stop at the other side of the range.
6. Target 1.5x risk (risk 1 to make 1.5). *Assumed:* one trade a day,
   no entry after 15:00, flat at 15:55 ET.

## Run
To test on MES itself, export MES 1-minute "Last" data from NinjaTrader's Historical Data window into `data/`.

    pip install -r requirements.txt
    python download_histdata.py 2019 2026
    python backtest.py data/SPX_histdata_1m.csv
    python backtest.py data/MES.txt
    python backtest.py data/MES.txt --stop retest --target 1.5
    python -m pytest

Pass `--tz` if the file is not in UTC; the program stops if the time zone looks wrong.
Files in `data/` are not committed.

## NinjaTrader
`ninjatrader/OrbRetest15.cs` is the same strategy for a 5-minute chart. It has not been
compiled in NinjaTrader. It refuses real-time trades on any account except the one named in
"Allowed account" (default `Sim101`).
