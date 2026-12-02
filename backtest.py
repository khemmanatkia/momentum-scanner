"""Backtest: scanner filter at 30 min after open + opening-range breakout.

Usage:
    python backtest.py                 # watchlist, last ~60 days (Yahoo 5-min limit)
    python backtest.py TSLA PLTR SOFI  # your own tickers
    python backtest.py --test          # self-check (no internet)

Rules (same as the README plan):
  - Signal: at the end of the first 30 min, the ticker passes score() using rvol
    of those 30 min vs the same 30 min on past days.
  - Entry: price breaks the 30-min range high within the next 30 min.
  - Stop: 30-min range low. At +1R sell half and move the stop to entry.
  - Exit the rest 2 hours after the open.
Results are in R (1R = the risk from entry to stop), so no position sizing needed.
Not investment advice.
"""
import sys

import pandas as pd

from momentum_scanner import WATCHLIST, intraday_rvol, score, today_vwap

OR_BARS = 6      # 30 min opening range (5-min bars)
LAST_ENTRY = 12  # no new entries after 60 min
EXIT_BAR = 24    # close what's left after 2 hours


def trade(day):
    """day: one day's 5-min bars from the open. Returns the trade's R, or None if no breakout."""
    hi, lo = day["High"].iloc[:OR_BARS].max(), day["Low"].iloc[:OR_BARS].min()
    for i in range(OR_BARS, min(LAST_ENTRY, len(day))):
        if day["High"].iloc[i] > hi:
            entry = max(hi, day["Open"].iloc[i])  # opened above the range -> fill at open
            break
    else:
        return None
    risk = entry - lo
    if risk <= 0:
        return None
    stop, size, r = lo, 1.0, 0.0
    end = min(EXIT_BAR, len(day))
    for j in range(i, end):
        # if one bar touches both stop and target, assume the stop hit first (conservative)
        if day["Low"].iloc[j] <= stop:
            return r + size * (stop - entry) / risk
        if size == 1.0 and day["High"].iloc[j] >= entry + risk:
            r, size, stop = 0.5, 0.5, entry
    return r + size * (day["Close"].iloc[end - 1] - entry) / risk


def backtest(tickers):
    import yfinance as yf
    daily = yf.download(tickers, period="1y", interval="1d", group_by="ticker",
                        progress=False, auto_adjust=True)
    bars = yf.download(tickers, period="60d", interval="5m", group_by="ticker",
                       progress=False, auto_adjust=True)
    trades = []
    for t in tickers:
        try:
            d, b = daily[t].dropna(), bars[t].dropna()
        except KeyError:
            continue
        days = [g for _, g in b.groupby(b.index.date)]
        for k in range(5, len(days)):  # need a few past days for rvol
            day, date = days[k], days[k].index[0].date()
            if len(day) < EXIT_BAR:
                continue
            hist = d[d.index.date <= date].copy()
            if hist.empty or hist.index[-1].date() != date:
                continue
            # what the scanner would see 30 min in: no later prices, no later volume
            hist.iloc[-1, hist.columns.get_loc("Close")] = day["Close"].iloc[OR_BARS - 1]
            rvol = intraday_rvol(pd.concat(days[max(0, k - 20):k] + [day.iloc[:OR_BARS]]))
            m = score(hist, rvol, today_vwap(day.iloc[:OR_BARS]))
            if m and m["pass"]:
                r = trade(day)
                if r is not None:
                    trades.append({"date": date, "ticker": t, "gap_%": m["gap_%"],
                                   "rvol": m["rvol"], "R": round(r, 2)})
    if not trades:
        print("No trades — no ticker passed the filter and broke out in this period.")
        return
    out = pd.DataFrame(trades).sort_values("date")
    print(out.to_string(index=False))
    wins = (out["R"] > 0).mean() * 100
    print(f"\n{len(out)} trades | win rate {wins:.0f}% | avg {out['R'].mean():+.2f}R"
          f" | total {out['R'].sum():+.2f}R | worst {out['R'].min():+.2f}R")


def _self_test():
    def day(rows):  # rows of (open, high, low, close)
        return pd.DataFrame(rows, columns=["Open", "High", "Low", "Close"])
    rng = [(10, 10.5, 10, 10.2)] * OR_BARS  # range 10.0-10.5
    flat = [(10.3, 10.4, 10.2, 10.3)]
    # no breakout
    assert trade(day(rng + flat * 30)) is None
    # breakout at 10.5 then stopped at 10.0 -> -1R
    assert trade(day(rng + [(10.4, 10.6, 10.4, 10.5), (10.4, 10.4, 9.9, 10.0)] + flat * 30)) == -1.0
    # breakout, hits +1R (11.0) -> half off, rest stopped at entry -> +0.5R
    assert trade(day(rng + [(10.4, 10.6, 10.4, 10.5), (10.6, 11.1, 10.6, 11.0),
                            (10.9, 10.9, 10.4, 10.5)] + flat * 30)) == 0.5
    # breakout, +1R, rest held to the time exit at 11.5 -> 0.5 + 0.5*2 = +1.5R
    assert trade(day(rng + [(10.4, 10.6, 10.4, 10.5), (10.6, 11.1, 10.6, 11.0)]
                     + [(11.5, 11.6, 11.4, 11.5)] * 30)) == 1.5
    # breakout too late (after LAST_ENTRY) is ignored
    assert trade(day(rng + flat * (LAST_ENTRY - OR_BARS) + [(10.4, 10.9, 10.4, 10.8)] * 20)) is None
    print("self-test OK")


if __name__ == "__main__":
    args = sys.argv[1:]
    if args == ["--test"]:
        _self_test()
    else:
        backtest([a.upper() for a in args] or WATCHLIST)
