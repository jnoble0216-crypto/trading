# trading

Backtester for a 15-minute opening range breakout with retest, for MES.

**Result on the S&P: no edge found. Do not trade this live.** 2019-01-02 to 2026-11-13, 1,587 trades,
one MES, target 1.5x risk, stop at the far side of the range: -$3,700 after estimated costs
(profit factor 0.95). A coin flip for direction did as well 31% of the time. Before costs it
made about $1.71 a trade; costs are about $4. An earlier 47-day test on MES bars made
money, which the longer test shows was luck.

Prices are an S&P 500 CFD from HistData.com, not MES. Over the four weeks that overlap, its
5-minute moves correlate 0.993 with MES. 58 days in Feb-Jul 2023 are missing their open.

## Other ideas tested
Same data, one MES, after estimated costs. Rules are in `orb/others.py`,
`orb/bos_fvg.py` and `orb/liquidity.py`. All years have now been charted for every idea, so the
newest 30% (from 2024-08-07) is used up: do not tune on it. New ideas need new data.

| Idea | Older 70% | Newest 30% | Verdict |
|---|---|---|---|
| momentum | +$4,602 | -$1,210 | failed the final check |
| last_half | -$5,289 | charted only | rejected |
| gap_fade | -$8,330 | charted only | rejected |
| bos_fvg (5-minute, 1.5x) | -$9,203 | -$4,205 | rejected |
| liquidity (sweep, 5-minute shift and gap, 1-minute trigger, 1.5x) | -$2,206 | -$2,063 | rejected |
| liquidity_4h (same, with untouched 4-hour swings as levels) | -$1,885 over all years | | rejected |
| liquidity_last_4h (same, with the last finished 4-hour candle's high and low; the trader's own rule) | -$2,811 over all years | | rejected |

`liquidity_4h` in 2026: 110 sweeps, 59 trades, 23 winners, -$751. That is HistData to Nov 13
(53 trades) plus real MES 1-minute bars from Yahoo for Nov 30 to Dec 29 (6 trades, all
stopped out). Nov 16-27 is missing. `liquidity_last_4h` over the same dates: 358 sweeps, 138
trades, 58 winners, -$1,148.

    python compare.py data/SPX_histdata_1m.csv
    python chart_data.py data/SPX_histdata_1m.csv results/charts.json

## What predicts the opening range? (7 markets)
`python edge_study.py` and `python target_study.py`, after `download_histdata.py` for each market.
78 ideas were chosen on the S&P before 2024-08-07 and checked on six other markets. None held up,
and price reached key levels no more often than the same distance the other way.

ORB retest at 2R, after costs, per trade: Nasdaq +0.043R (t = 1.6, +$16,910 on one MNQ, worst drop
$6,240), and negative on the S&P, gold, oil, euro, DAX and FTSE. The Nasdaq is the best of seven, so
it is a lead, not proof. Yahoo futures, Nov 16 to Dec 29 2026: MNQ +$4,266 (24 trades), MES +$2,003 (21).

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

## Pre-open line (Nasdaq)
`python line_study.py`: price leaves the 8:30-9:25 median price by half a normal opening range
between 9:25 and 10:00, then returns by 10:30. In 2026 (254 days, to Dec 30): 152 days, 88 of them
down then back up. After returning, it left again on the same side first on 82 of 152: a coin flip.

Looser count for drops only: it fell half a range below the line on 140 days in 2026 and won back at
least half of the drop by 10:30 on 125, or three quarters on 107. From the half-way bounce, price
reached the line before a new low 81 of 123 times in 2026, but 531 of 958 (55%) since 2019.

`python bounce_study.py` trades it, buying the bounce or selling at the line, 56 versions, 2019 to
Nov 13 2026. Three averaged above zero per trade (best +0.018R) and none was convincing on both sides
of 2024-08-07. Win rates of 60-83% came with losses 1.5 to 4 times the size of the wins.

## NinjaTrader
`ninjatrader/OrbRetest15.cs` is the ORB retest for a 5-minute MNQ chart in NinjaTrader Desktop:
one contract, 2R target, at most $250 risk per trade, $98,000 account floor. It refuses any other
instrument, and any real-time account except "Allowed account" (default `Sim101`).

`python ninjatrader/check/check.py` compiles it against a small stand-in for NinjaTrader and
checks its entries against Python's. It has never been run in NinjaTrader itself. Exits are not
covered by that check.

The $250 limit is about an eighth of the $2,000 drawdown. On 2019-2026 Nasdaq prices it kept
1,143 of 1,580 trades (+$11,885, worst drop $2,296, floor hit from 5% of starting points), but
since 2025 it skips about 60% of trades, because ranges have grown.
