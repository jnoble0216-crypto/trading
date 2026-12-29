# trading

Backtester for a 15-minute opening range breakout with retest, for MES.

**No real-data result exists yet.** The tests only show that the code follows the rules.

## Rules
1. High and low of 9:30-9:45 ET.
2. A 5-minute candle closes beyond a line.
3. A later candle touches the line again.
4. That candle or a later one closes back beyond the line, green for a buy, red for a sell.
5. Enter at the next bar. Stop at the other side of the range.
6. *Assumed, not specified by the trader:* target 2x risk, one trade a day,
   no entry after 15:00, flat at 15:55 ET.

## Run
In NinjaTrader, export MES 1-minute "Last" data from the Historical Data window into `data/`.

    pip install -r requirements.txt
    python backtest.py data/MES.txt
    python backtest.py data/MES.txt --stop retest --target 1.5
    python -m pytest

Pass `--tz` if the file is not in UTC; the program stops if the time zone looks wrong.
Files in `data/` are not committed.

## NinjaTrader
`ninjatrader/OrbRetest15.cs` is the same strategy for a 5-minute chart. It has not been
compiled in NinjaTrader. It refuses real-time trades on any account except the one named in
"Allowed account" (default `Sim101`).
