"""Is there an edge, or is it luck?"""
import numpy as np
from .strategy import sessions, find_signal, simulate


def summary(trades, point_value=5.0, fees=2.0):
    d = trades.points.to_numpy() * point_value - fees
    win, loss = d[d > 0], d[d <= 0]
    streak = best = 0
    for x in d:
        streak = streak + 1 if x <= 0 else 0
        best = max(best, streak)
    rng = np.random.default_rng(0)
    boot = d[rng.integers(0, len(d), (5000, len(d)))].mean(axis=1)
    return dict(trades=len(d), win_rate=len(win) / len(d),
                avg_win=win.mean() if len(win) else 0.0,
                avg_loss=loss.mean() if len(loss) else 0.0,
                per_trade=d.mean(), total=d.sum(),
                profit_factor=win.sum() / -loss.sum() if loss.sum() else float("inf"),
                losing_streak=best, avg_risk=trades.risk.mean() * point_value,
                ci=tuple(np.percentile(boot, [2.5, 97.5])))


def coin_flip_p(df, p, runs=1000, seed=0):
    """Same entry times and stop distances, but direction chosen by coin flip.

    Returns the share of coin-flip runs that did at least as well as the strategy.
    Under about 0.05 suggests the direction signal adds something.
    """
    real, flip = [], []
    for _, day, five, hi, lo in sessions(df):
        sig = find_signal(five, hi, lo, p)
        if not sig:
            continue
        t, side, stop = sig
        a = simulate(day, t, side, stop, p)
        if not a:
            continue
        ref = day.open[day.index >= t].iloc[0]
        b = simulate(day, t, -side, 2 * ref - stop, p)
        if b:
            real.append(a["points"])
            flip.append(b["points"])
    real, flip = np.array(real), np.array(flip)
    keep = np.random.default_rng(seed).random((runs, len(real))) < 0.5
    sims = np.where(keep, real, flip).mean(axis=1)
    return float((1 + (sims >= real.mean()).sum()) / (runs + 1))
