"""Plans next to the breakout scan.

    python night.py dip                  # before the open: buy, hold or sell the chip fund SOXL tonight, and the stock for the small trade
    python night.py panic                # from 8:57 New York: has the market fallen enough tonight, and what to buy right after the open
    python night.py overnight            # from 11:20 New York: the 3 strongest big stocks, to hold until tomorrow's open
    python night.py --test               # self-check (no internet)

Not investment advice. Test results are in the momentum-trading skill.
"""
import datetime as dt
import math
import pathlib
import sys
import time

import pandas as pd

from watch import NY

# shortcut: fixed list of the stocks that traded >= $30M/day in December 2026, biggest first; rebuild it every 2-3 months
LIST = pathlib.Path(__file__).with_name("liquid_stocks.txt")
PANIC_PCT = 2.0  # % of liquid stocks that must be down 10%+ in 5 days AND trade 2%+ lower before the open


def history(d):
    """d: daily bars for many stocks, last row = yesterday. One row per stock."""
    c, prev = d["Close"], d["Close"].shift(1)
    tr = pd.concat([d["High"] - d["Low"], (d["High"] - prev).abs(), (d["Low"] - prev).abs()]).groupby(level=0).max()
    return pd.DataFrame({
        "close": c.iloc[-1],
        "r1": (c.iloc[-1] / c.iloc[-2] - 1) * 100,
        "r5": (c.iloc[-1] / c.iloc[-6] - 1) * 100,
        "atr": (tr / prev).tail(14).mean() * 100,
        "dv": (c * d["Volume"]).tail(20).mean(),
    }).dropna()


def liquid(s):
    return s[(s["dv"] >= 50e6) & (s["close"] >= 5)]


def panic_picks(s, now):
    """s: history(); now: prices before the open (none = no trade yet = unchanged). Returns (% of liquid stocks in free fall, up to 3 stocks to buy)."""
    big = liquid(s).assign(now=now)
    big["gap"] = (big["now"] / big["close"] - 1) * 100
    fall = big[(big["r5"] <= -10) & big["gap"].between(-50, -2, inclusive="right")]  # -50% or more: a stock split
    pick = fall[(fall["now"] >= 6.67) & (fall["dv"] >= 150e6) & (fall["r1"] <= -3) & (fall["gap"] <= -3) & (fall["atr"] <= 11)]
    return len(fall) / len(big) * 100, pick.nsmallest(3, "gap")


def dip_plan(c, v):
    """c, v: daily closes and volumes up to yesterday, QQQ included. (what to do with SOXL tonight, QQQ's last day in %, the stock for the small trade)"""
    q = c["QQQ"].pct_change().tail(2) * 100
    act = {(False, True): "BUY", (True, True): "HOLD", (True, False): "SELL", (False, False): "NOTHING"}[tuple(q < 0)]
    c = c.drop(columns="QQQ")
    strong = (c.iloc[-1] >= 1.5 * c.iloc[-127]) & (c.iloc[-1] >= 6.67)  # up 50%+ in 6 months
    return act, q.iloc[-1], (c * v[c.columns]).tail(20).mean()[strong].nlargest(1).index[0]


def past_nights(d, h):
    """d: daily bars, h: hourly opens (New York time). What the overnight plan made each night, in % before fees."""
    ok = ((d["Close"] * d["Volume"]).rolling(20).mean() >= 300e6) & (d["Close"] >= 6.67)
    ok = ok.set_axis(ok.index.date).shift(1)  # judged on the evening before
    first, entry = (h.between_time(t, t).pipe(lambda x: x.set_axis(x.index.date)) for t in ("09:30", "11:30"))
    first, entry = first.align(entry, join="outer")
    up = (entry / first - 1).where(ok.reindex(index=entry.index, columns=entry.columns).eq(True))
    top = up.rank(axis=1, ascending=False, method="first") <= 3
    return ((first.shift(-1) / entry - 1) * 100).where(top).mean(axis=1).dropna(), top


def bars(tickers, pauses=(20, 40, 60), **kw):
    """Yahoo refuses part of a big request now and then, so wait and ask again for the stocks that are missing."""
    import yfinance as yf
    left, parts = list(tickers), []
    for pause in (0, *pauses):
        time.sleep(pause)
        d = yf.download(left, progress=False, auto_adjust=False, **kw)
        got = d["Close"].columns[d["Close"].notna().any()]
        parts.append(d.loc[:, d.columns.get_level_values(1).isin(got)])
        left = [t for t in left if t not in got]
        if len(left) <= 0.02 * len(tickers):
            break
    else:
        if pauses:
            print(f"WARNING: no {kw['interval']} prices for {len(left)} of {len(tickers)} stocks", flush=True)
    return pd.concat(parts, axis=1).sort_index(axis=1).dropna(how="all")


def daily(n, period, extra=()):
    """Daily bars up to yesterday for the n biggest stocks on the list."""
    d = bars([*LIST.read_text().split()[:n], *extra], period=period, interval="1d")
    d = d[d.index.date < dt.datetime.now(NY).date()]  # today's bar is unfinished
    return d.loc[:, d.columns.get_level_values(1).isin(d["Close"].iloc[-1].dropna().index)]


def today(tickers, pauses=(5, 10), **kw):
    """Today's 1-minute bars: (opening prices, latest prices), or (None, None) if there are none yet."""
    d = bars(tickers, pauses, period="1d", interval="1m", **kw)
    d = d[d.index.tz_convert(NY).date == dt.datetime.now(NY).date()] if len(d) else d
    return (d["Open"].bfill().iloc[0], d["Close"].ffill().iloc[-1]) if len(d) else (None, None)


def wait(hhmmss):
    left = (dt.datetime.combine(dt.datetime.now(NY).date(), dt.time.fromisoformat(hhmmss), NY) - dt.datetime.now(NY)).total_seconds()
    time.sleep(max(0, left))


def panic():
    s = history(daily(None, "3mo"))
    big = liquid(s)
    fall, need = big[big["r5"] <= -10], math.ceil(len(big) * PANIC_PCT / 100)
    print(f"{len(fall)} of {len(big)} liquid stocks fell 10%+ in 5 days; {need} of them must trade 2%+ lower before the open", flush=True)
    if len(fall) < need:
        return print("NO TRADE TONIGHT (whatever the prices before the open)")
    now = today(fall.index, (5,), prepost=True)[1]
    if now is None:
        return print("NO PRICES: market closed today, or Yahoo is late")
    pct, pick = panic_picks(s, now)
    print(f"{'PANIC NIGHT' if pct >= PANIC_PCT and len(pick) else 'NO TRADE TONIGHT'}: {pct:.2f}% of liquid stocks (needs {PANIC_PCT}%), {now.notna().sum()} prices in, {dt.datetime.now(NY):%H:%M:%S} New York")
    if pct >= PANIC_PCT and len(pick):
        print(pick[["now", "gap", "r1", "r5", "atr"]].round(2).to_string())


def dip():
    d = daily(400, "9mo", ("QQQ",))
    act, q, small = dip_plan(d["Close"].assign(QQQ=d["Adj Close"]["QQQ"]), d["Volume"])  # adjusted: a dividend is not a fall
    print(f"QQQ closed {q:+.2f}% on {d.index[-1]:%a %d %b}. SOXL tonight: {act}. Small trade when SOXL is not bought: {small} (last close {d['Close'][small].iloc[-1]:.2f})")


def overnight():
    d = daily(1000, "6mo")
    dv = (d["Close"] * d["Volume"]).rolling(20).mean()
    ok = (dv >= 300e6) & (d["Close"] >= 6.67)
    h = bars(ok.columns[ok.tail(62).any()], period="6mo", interval="60m")["Open"].tz_convert(NY)
    made, top = past_nights(d, h)
    t = made.tail(60)
    print(f"SCORE last {len(t)} nights: {t.mean():+.2f}% a night before fees, {(t > 0).sum()} won, all together {((1 + t / 100).prod() - 1) * 100:+.0f}%")
    print(f"LAST NIGHT {made.index[-1]}: {' '.join(top.columns[top.loc[made.index[-1]]])} {made.iloc[-1]:+.2f}%", flush=True)
    wait("11:30:05")
    o, last = today(ok.columns[ok.iloc[-1]])
    if o is None:
        return print("NO PRICES: market closed today, or Yahoo is late")
    up = ((last / o - 1) * 100).nlargest(3)
    print(f"TONIGHT {dt.datetime.now(NY):%H:%M:%S} New York")
    print(pd.DataFrame({"now": last, "up_from_open_%": up}).loc[up.index].round(2).to_string())


def _self_test():
    # 100 liquid stocks; 3 of them in free fall is 3% of the market
    days = pd.date_range("2026-01-01", periods=30, freq="B")
    c = pd.DataFrame({f"S{k}": [50.0] * 30 for k in range(100)}, index=days)
    for k in range(4):
        c.iloc[-2:, k] = [46.0, 42.0]
    s = history(pd.concat({"Close": c, "High": c + 0.5, "Low": c - 0.5, "Volume": c * 0 + 5e6}, axis=1))
    assert round(s.loc["S0", "r5"]) == -16 and round(s.loc["S0", "r1"], 1) == -8.7 and s.loc["S9", "dv"] == 250e6
    pct, pick = panic_picks(s, pd.Series({"S0": 40.0, "S1": 38.0, "S2": 41.0, "S3": 21.0, "S9": 40.0}))
    assert pct == 3.0 and list(pick.index) == ["S1", "S0"], (pct, pick)  # S2 is only 2.4% lower, S3 was split 2:1, S9 never fell before today
    assert panic_picks(s, pd.Series({"S0": 40.0}))[0] == 1.0
    # dip: only the last two QQQ closes decide; the small trade is the most traded stock that is up 50%+ in 6 months
    c = pd.DataFrame({"QQQ": 100.0, "BIG": 100.0, "UP": 100.0, "UP2": 100.0, "PENNY": 2.0}, index=pd.date_range("2026-01-01", periods=140, freq="B"))
    c.iloc[-1, 2:] = [160.0, 200.0, 5.0]
    v = c * 0 + [9e6, 9e6, 3e6, 2e6, 9e9]
    for last3, act in {(100, 101, 99): "BUY", (100, 99, 98): "HOLD", (100, 99, 99.5): "SELL", (100, 101, 101): "NOTHING"}.items():
        c.iloc[-3:, 0] = last3
        assert dip_plan(c, v)[::2] == (act, "UP"), (last3, dip_plan(c, v))
    # overnight: A, B, C lead at 11:30 and are sold at the next open; Z is bigger but too thinly traded
    names, two = list("ABCDZ"), pd.date_range("2026-03-02", periods=25, freq="B")
    px = pd.DataFrame(100.0, index=two, columns=names)
    vol = px * 0 + 4e6
    vol["Z"] = 1e4
    h = pd.DataFrame(100.0, columns=names, index=pd.DatetimeIndex([x + pd.Timedelta(t) for x in two[-2:] for t in ("9h30min", "11h30min")], tz=NY))
    h.iloc[1] = [110, 108, 106, 101, 150]
    h.iloc[2] = [121, 108, 106, 50, 50]
    made, top = past_nights(pd.concat({"Close": px, "Volume": vol}, axis=1), h)
    assert list(top.columns[top.iloc[0]]) == ["A", "B", "C"] and round(made.iloc[0], 2) == 3.33 and len(made) == 1, (made, top)
    print("self-test OK")


if __name__ == "__main__":
    {"dip": dip, "panic": panic, "overnight": overnight, "--test": _self_test}[sys.argv[1]]()
