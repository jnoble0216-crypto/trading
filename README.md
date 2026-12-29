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
| Modelled call spread (0.65 / 0.30 delta) | -7.5% | -20.6% | 26% | -13.0% to -2.0% |
| Call spread, no early exit | -6.3% | -9.8% | 44% | -15.2% to +2.4% |

Spreads are very sensitive to fills. By cost per leg, per side, the same-exits spread averages
-7.5% at 3%, -2.2% at 1.5% and +3.4% at zero (95% range -3.0% to +9.7%).

## Limits

- Option results are **modelled** (Black-Scholes, volatility estimated from the stock's
  past moves and held constant, 3% cost per side on each leg), not real option prices. Both legs of a spread use the same
  volatility; in practice the sold call often brings in less than that.
- `universe.txt` is a recent S&P 500 + Nasdaq 100 list. Companies that failed or left the
  indexes are missing, which probably flatters the stock returns.
- Prices exclude dividends. Earnings dates and bid/ask spreads aren't checked.
- Trades are averaged one by one; this isn't an account simulation.
- Tuning the constants until the backtest looks good would make it meaningless.
