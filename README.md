# trading

Scanner and backtest for a call-buying idea: QQQ above its 8/21/50 EMAs, a strong
stock, and a breakout from a cup.

    pip install -r requirements.txt
    python scan.py       # after the close (4:15pm ET or later)
    python backtest.py   # options: --iv 1.1 --cost 0.03
    pytest

## Rules (constants at the top of `strategy.py`)

- **QQQ:** closes above its 8, 21 and 50 EMAs.
- **Strong stock:** top 20% of the universe on combined 1- and 3-month return.
- **Cup:** 35-130 trading days, 12-30% deep, low near the middle, rounded not V-shaped.
- **Breakout:** first close above the left rim, on at least 1.3x average volume.
- **Trade:** buy a 0.65-delta, 60-day call at the next open. Sell at the open after a
  close below the rim, or with about 21 days left.

## Result, December 2026: no edge found

387 full-strategy trades, 2017-2026:

| | Mean | Median | Winners | 95% range of mean |
|---|---|---|---|---|
| Stock, held 27 trading days | +1.2% | +1.0% | 55% | -0.6% to +2.9% |
| Same, minus the average stock | 0.0% | -1.2% | 46% | -1.1% to +1.1% |
| Modelled call | -7.4% | -24.2% | 23% | -15.3% to +0.4% |

## Limits

- Option results are **modelled** (Black-Scholes, volatility estimated from the stock's
  past moves and held constant, 3% cost per side), not real option prices.
- `universe.txt` is a recent S&P 500 + Nasdaq 100 list. Companies that failed or left the
  indexes are missing, which probably flatters the stock returns.
- Prices exclude dividends. Earnings dates and bid/ask spreads aren't checked.
- Trades are averaged one by one; this isn't an account simulation.
- Tuning the constants until the backtest looks good would make it meaningless.
