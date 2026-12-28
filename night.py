"""Two plans next to the breakout scan. Start each a few minutes early; it waits for the right minute.

    python night.py panic                # from 9:20 New York: did the market fall enough tonight, and what to buy at the open
    python night.py sell 1 ABC=40.27     # bought 1 trading night ago at 40.27: sell now? Waits for the next check, 9:31 or 11:28 New York
    python night.py overnight            # from 11:20 New York: the 3 strongest big stocks, to hold until tomorrow's open
    python night.py --test               # self-check (no internet)

Not investment advice. Test results are in the momentum-trading skill.
"""
import datetime as dt
import math
import pathlib
import sys
import time

import numpy as np
import pandas as pd

from watch import NY

# shortcut: fixed list of the stocks that traded >= $30M/day in December 2026, biggest first; rebuild it every 2-3 months
LIST = pathlib.Path(__file__).with_name("liquid_stocks.txt")
# % of liquid stocks that must be down 10%+ in 5 days AND open 2%+ lower. Between the two it only counts if the Nasdaq opens lower too
PANIC_PCT, DROP_PCT = 2.0, 0.3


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


def panic_picks(s, opened):
    """s: history(); opened: today's opening prices. Returns (% of liquid stocks in free fall, up to 3 stocks to buy)."""
    big = s[(s["dv"] >= 50e6) & (s["close"] >= 5)].assign(open=opened)
    big["gap"] = (big["open"] / big["close"] - 1) * 100
    fall = big[(big["r5"] <= -10) & (big["gap"] <= -2)]
    pick = fall[(fall["open"] >= 6.67) & (fall["dv"] >= 150e6) & (fall["r1"] <= -3) & (fall["gap"] <= -3) & (fall["atr"] <= 11)]
    return len(fall) / len(big) * 100, pick.nsmallest(3, "gap")


def groups(d, s):
    """The 15 stocks that moved most like each stock over the last 6 months, without the last week."""
    r = d["Close"].pct_change(fill_method=None).iloc[1:-5].clip(-0.3, 0.3)
    r = r[r.columns.intersection(s.index[(s["dv"] >= 100e6) & (s["close"] >= 5)])]
    r = r.loc[:, r.notna().mean() > 0.9].fillna(0)
    like = r.sub(r.mean(axis=1), axis=0).corr().to_numpy(copy=True)
    np.fill_diagonal(like, -9)
    return {t: r.columns[np.argsort(-like[k])[:15]] for k, t in enumerate(r.columns)}


def drop_candidates(s):
    """What a night with a smaller fall can pick from, known before the open; widest daily range first."""
    return s[(s["dv"] >= 150e6) & (s["r5"] <= -5) & (s["atr"] <= 11)].sort_values("atr", ascending=False)


def drop_pick(s, opened, group):
    """The widest daily range among the stocks that open 1 to 6 points further down than their group: falling with it, not on news of their own."""
    gap = (opened / s["close"] - 1) * 100
    c = drop_candidates(s).assign(open=opened, gap=gap)
    c["group"] = [g.mean() if g.count() >= 10 else math.nan for g in (gap.reindex(group.get(t, [])) for t in c.index)]
    return c[(c["open"] >= 6.67) & (c["gap"] <= -1) & (c["gap"] - c["group"]).between(-6, -1)].head(1)


def verdict(up, night, late):
    """up: % above the buying price. night: trading nights since the buy. late: the 11:28 check, not the opening one."""
    return "SELL" if up >= 1 or (night >= 3 and late) else "HOLD"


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


def today(tickers, pauses=(5, 10)):
    """Today's 1-minute bars: (opening prices, latest prices), or (None, None) if there are none yet."""
    d = bars(tickers, pauses, period="1d", interval="1m")
    d = d[d.index.tz_convert(NY).date == dt.datetime.now(NY).date()] if len(d) else d
    return (d["Open"].bfill().iloc[0], d["Close"].ffill().iloc[-1]) if len(d) else (None, None)


def opens(tickers, known=None):
    """Opening and latest price of each stock. Yahoo leaves some out of every answer, so ask again for those, 8 times at most."""
    p = pd.DataFrame(columns=["open", "now"], dtype=float) if known is None else known
    for _ in range(8):
        left = [t for t in tickers if t not in p.index]
        if len(left) <= 0.1 * len(tickers) and "QQQ" not in left:
            break
        o, last = today(left, pauses=())
        if o is not None:
            p = pd.concat([p, pd.DataFrame({"open": o, "now": last}).dropna()])
        time.sleep(3)
    return p


def wait(hhmmss):
    left = (dt.datetime.combine(dt.datetime.now(NY).date(), dt.time.fromisoformat(hhmmss), NY) - dt.datetime.now(NY)).total_seconds()
    time.sleep(max(0, left))


def panic():
    d = daily(None, "6mo", extra=["QQQ"])
    qqq = d["Close"]["QQQ"].iloc[-1]
    s = history(d).drop("QQQ")
    big = s[(s["dv"] >= 50e6) & (s["close"] >= 5)]
    fall, need = big[big["r5"] <= -10], math.ceil(len(big) * DROP_PCT / 100)
    print(f"{len(fall)} of {len(big)} liquid stocks fell 10%+ in 5 days; {need} of them must open 2%+ lower, {math.ceil(len(big) * PANIC_PCT / 100)} for a panic night", flush=True)
    if len(fall) < need:
        return print("NO TRADE TONIGHT (known before the open)")
    group = groups(d, s)
    # shortcut: only the 60 candidates with the widest range; the pick was never lower on the list than 64th in 10 years, 16th on 95% of nights
    cand = drop_candidates(s).index[:60]
    wait("09:30:20")
    p = opens(fall.index.union(cand).union(["QQQ"]))
    if p.empty:
        return print("NO PRICES: market closed today, or Yahoo is late")
    pct, pick = panic_picks(s, p["open"])
    nasdaq = (p["open"].get("QQQ", math.nan) / qqq - 1) * 100
    name = "PANIC NIGHT"
    if pct < PANIC_PCT or not len(pick):
        name, pick = "DROP NIGHT", pick[:0]
        down = [t for t in cand if p["open"].get(t, math.nan) <= 0.99 * s["close"][t]] if pct >= DROP_PCT and nasdaq < 0 else []
        while down and not len(pick):  # ten at a time: each brings a group of 15 more prices to ask for
            p = opens({g for t in down[:10] for g in group.get(t, [])}, p)
            pick, down = drop_pick(s, p["open"], group), down[10:]
    print(f"{name if len(pick) else 'NO TRADE TONIGHT'}: {pct:.2f}% of liquid stocks (needs {DROP_PCT}% and a lower Nasdaq, or {PANIC_PCT}%), Nasdaq opened {nasdaq:+.2f}%, {len(p)} opening prices in, {dt.datetime.now(NY):%H:%M:%S} New York")
    if len(pick):
        print(pick.assign(now=p["now"])[["open", "now", "gap", "r1", "r5", "atr"]].round(2).to_string())


def sell(night, *paid):
    late = night == "0" or dt.datetime.now(NY).time() >= dt.time(9, 45)
    wait("11:28:00" if late else "09:31:00")
    paid = {t: float(x) for t, x in (y.split("=") for y in paid)}
    now = opens(paid)["now"]
    for t, x in paid.items():
        up = (now.get(t, math.nan) / x - 1) * 100
        print(f"{verdict(up, int(night), late) if up == up else 'NO PRICE'} {t}: {now.get(t, math.nan):.2f} is {up:+.2f}% from {x}, night {night}, {'last' if late else 'first'} check tonight")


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
    # 100 liquid stocks; 3 of them in free fall is 3% of the market, 1 is not enough for a panic night
    days = pd.date_range("2026-01-01", periods=30, freq="B")
    c = pd.DataFrame({f"S{k}": [50.0] * 30 for k in range(100)}, index=days)
    for k in range(3):
        c.iloc[-2:, k] = [46.0, 42.0]
    d = pd.concat({"Close": c, "High": c + 0.5, "Low": c - 0.5, "Volume": c * 0 + 5e6}, axis=1)
    s = history(d)
    assert round(s.loc["S0", "r5"]) == -16 and round(s.loc["S0", "r1"], 1) == -8.7 and s.loc["S9", "dv"] == 250e6
    pct, pick = panic_picks(s, pd.Series({"S0": 40.0, "S1": 38.0, "S2": 41.0, "S9": 40.0}))
    assert pct == 3.0 and list(pick.index) == ["S1", "S0"], (pct, pick)  # S2 opened only 2.4% lower, S9 never fell before today
    assert panic_picks(s, pd.Series({"S0": 40.0}))[0] == 1.0
    # a smaller fall: W0-W15 move together; W0 opens 4 points below the others, W1 fell on its own news (9 below), S5 is no candidate
    wave = 1 + 0.02 * np.sin(np.arange(30.0))
    c2 = c.assign(**{f"W{k}": 50 * wave for k in range(17)})
    c2.iloc[-6:, -17:] = np.repeat([[50], [49], [48], [47], [46], [45.0]], 17, axis=1)
    s2 = history(pd.concat({"Close": c2, "High": c2 + 0.5, "Low": c2 - 0.5, "Volume": c2 * 0 + 5e6}, axis=1))
    g = groups(pd.concat({"Close": c2}, axis=1), s2)
    assert len(g["W0"]) == 15 and all(t[0] == "W" for t in g["W0"]), g["W0"]
    low = pd.Series(45 * 0.98, index=[f"W{k}" for k in range(17)]).pipe(lambda x: x.where(x.index != "W0", 45 * 0.94).where(x.index != "W1", 45 * 0.89))
    assert list(drop_pick(s2, low, g).index) == ["W0"], drop_pick(s2, low, g)
    assert [verdict(1.0, 0, True), verdict(0.9, 3, False), verdict(-20, 3, True), verdict(-20, 2, True)] == ["SELL", "HOLD", "SELL", "HOLD"]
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
    {"panic": panic, "sell": sell, "overnight": overnight, "--test": _self_test}[sys.argv[1]](*sys.argv[2:])
