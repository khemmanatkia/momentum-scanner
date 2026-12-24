"""Momentum stock scanner (pre-market / at open).

Usage:
    pip install yfinance pandas
    python momentum_scanner.py                 # scan watchlist + today's top movers
    python momentum_scanner.py TSLA PLTR SOFI  # scan your own tickers
    python momentum_scanner.py --test          # run self-check (no internet)

Not investment advice. Always set a stop-loss.
"""
import sys

import pandas as pd

# shortcut: fixed watchlist, swap for a full-market list (e.g. Finviz export) if you need wider coverage
WATCHLIST = [
    # crypto miners / crypto
    "MARA", "RIOT", "CLSK", "MSTR", "COIN", "IREN", "CIFR", "WULF", "BTDR", "HUT", "CORZ", "APLD",
    # quantum / AI small caps
    "IONQ", "RGTI", "QBTS", "QUBT", "SOUN", "BBAI", "AI", "PATH", "NBIS", "CRWV", "TEM", "SERV", "POET",
    # space / drones / nuclear
    "RKLB", "ASTS", "LUNR", "RDW", "PL", "ACHR", "JOBY", "RCAT", "ONDS", "OKLO", "SMR", "NNE", "SPCE",
    # EV / battery / energy
    "RIVN", "LCID", "NIO", "XPEV", "LI", "PLUG", "QS", "SLDP", "EOSE", "BLNK", "WOLF", "TMC", "UAMY",
    # fintech / meme / biotech / misc
    "SOFI", "HOOD", "AFRM", "UPST", "OPEN", "HIMS", "SMCI", "SNAP", "GME", "AMC", "DJT", "FUBO",
    "TLRY", "SNDL", "CLOV", "LMND", "BYND", "PTON", "NVAX", "RXRX", "MVIS"]

MIN_GAP = 4.0         # % gap vs yesterday's close (3% -> 4% on 24 Dec 2026; test notes in the momentum-trading skill)
MIN_RVOL = 2.0        # today's volume / 20-day average
MIN_AVG_VOL = 1_000_000
MIN_PRICE = 2.0       # below this, Dime's $0.01/share fee costs ~1%+ per round trip
MIN_RSI = 55          # 50 -> 55 on 24 Dec 2026, same notes
MIN_DOLLAR_VOL = 20_000_000  # avg_vol x price; under $20M/day lost in 7 of 8 quarters (2025-2026 test)
MAX_RUN_5D = 20       # % rise over the 5 trading days before today; bigger runs did worse in 7 of 8 quarters


def rsi(close, n=14):
    d = close.diff()
    up = d.clip(lower=0).ewm(alpha=1 / n, adjust=False).mean()
    down = (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False).mean()
    return 100 - 100 / (1 + up / down)


def intraday_rvol(bars):
    """bars: 5-min regular-session bars, several days. Today's volume so far vs the
    average volume over the same number of opening bars on earlier days."""
    days = [g["Volume"] for _, g in bars.groupby(bars.index.date)]
    if len(days) < 2:
        return None
    today, past = days[-1], days[-21:-1]
    avg = sum(d.iloc[:len(today)].sum() for d in past) / len(past)
    return round(today.sum() / avg, 2) if avg else None


def today_vwap(bars):
    """bars: 5-min bars; VWAP of the last day in them."""
    day = bars[bars.index.date == bars.index[-1].date()]
    typical = (day["High"] + day["Low"] + day["Close"]) / 3
    return (typical * day["Volume"]).sum() / day["Volume"].sum() if day["Volume"].sum() else None


def score(df, rvol=None, vwap=None):
    """df: daily OHLCV, last row = today. rvol: time-of-day rvol (falls back to full-day).
    vwap: today's VWAP so far (skipped if None). Returns dict of metrics or None if not enough data."""
    if len(df) < 51:
        return None
    c, v = df["Close"], df["Volume"]
    avg_vol = v.iloc[-21:-1].mean()
    ema20, ema50 = c.ewm(span=20).mean().iloc[-1], c.ewm(span=50).mean().iloc[-1]
    m = {
        "price": round(c.iloc[-1], 2),
        "gap_%": round((df["Open"].iloc[-1] / c.iloc[-2] - 1) * 100, 2),
        "rvol": rvol if rvol is not None else (round(v.iloc[-1] / avg_vol, 2) if avg_vol else 0),
        "avg_vol": int(avg_vol),
        "above_ema20": c.iloc[-1] > ema20,
        "above_ema50": c.iloc[-1] > ema50,
        # UP = price > EMA20 > EMA50 (stacked uptrend), DOWN = the reverse
        "trend": "UP" if c.iloc[-1] > ema20 > ema50 else "DOWN" if c.iloc[-1] < ema20 < ema50 else "MIX",
        "hi52_%": round((c.iloc[-1] / df["High"].iloc[-252:].max() - 1) * 100, 1),
        "above_vwap": None if vwap is None else bool(c.iloc[-1] > vwap),
        "rsi": round(rsi(c).iloc[-1], 1),
        "run5_%": round((c.iloc[-2] / c.iloc[-7] - 1) * 100, 1),  # yesterday's close vs 5 trading days earlier
    }
    m["pass"] = (m["gap_%"] >= MIN_GAP and m["rvol"] >= MIN_RVOL and m["avg_vol"] >= MIN_AVG_VOL
                 and m["price"] >= MIN_PRICE and m["avg_vol"] * m["price"] >= MIN_DOLLAR_VOL and m["above_vwap"] is not False
                 and m["above_ema20"] and m["above_ema50"] and MIN_RSI <= m["rsi"] <= 80
                 and m["run5_%"] <= MAX_RUN_5D)
    return m


def movers(n=50):
    """Today's market-wide movers from Yahoo screeners; empty list if Yahoo fails."""
    import yfinance as yf
    out = []
    for key in ("day_gainers", "small_cap_gainers", "most_actives"):
        try:
            out += [q["symbol"] for q in yf.screen(key, count=n)["quotes"]]
        except Exception as e:  # screener is a bonus; the fixed watchlist still runs
            print(f"screener {key} failed: {e}")
    return out


def scan(tickers):
    import yfinance as yf
    data = yf.download(tickers, period="1y", interval="1d", group_by="ticker",
                       progress=False, auto_adjust=True)
    # 5-min bars so rvol compares the same time of day, not a partial day vs full days
    bars = yf.download(tickers, period="1mo", interval="5m", group_by="ticker",
                       progress=False, auto_adjust=True)
    rows = []
    for t in tickers:
        try:
            b = bars[t].dropna()
            m = score(data[t].dropna(), intraday_rvol(b), today_vwap(b) if len(b) else None)
        except KeyError:
            m = None
        if m:
            rows.append({"ticker": t, **m})
    if not rows:
        print("No data — check internet connection or tickers.")
        return
    out = pd.DataFrame(rows).sort_values(["pass", "rvol"], ascending=False)
    cols = ["ticker", "price", "gap_%", "rvol", "avg_vol", "trend", "above_vwap", "hi52_%", "rsi", "run5_%", "pass"]
    print(out[cols].to_string(index=False))
    hits = out[out["pass"]]
    print(f"\n{len(hits)} ticker(s) passed: {', '.join(hits['ticker']) or '-'}")
    for t in hits["ticker"]:
        print(catalyst(t))
    print("Tip: wait 15-30 min after open, buy break of that range high, stop below its low.")


def catalyst(t):
    """Float, short interest and the last 48h of headlines: a gap with news tends to hold better."""
    import time
    import yfinance as yf
    lines = [f"\n--- {t} ---"]
    try:
        i = yf.Ticker(t).info
        fl, sp = i.get("floatShares"), i.get("shortPercentOfFloat")
        lines.append(f"float {fl / 1e6:.0f}M" if fl else "float ?")
        lines[-1] += f" | short {sp * 100:.1f}% of float" if sp else ""
    except Exception as e:
        lines.append(f"float/short unavailable: {e}")
    try:
        news = [n for n in yf.Search(t, news_count=8, max_results=0).news
                if t in (n.get("relatedTickers") or []) and time.time() - n["providerPublishTime"] < 48 * 3600]
        lines += [f"news: {n['title'][:100]} ({n.get('publisher', '')})" for n in news[:3]]
        if not news:
            lines.append("news: none in last 48h -- gap without a catalyst, be careful")
    except Exception as e:
        lines.append(f"news unavailable: {e}")
    return "\n".join(lines)


def _self_test():
    n = 60
    close = pd.Series([10 + i * 0.1 for i in range(n)], dtype=float)
    vol = pd.Series([2_000_000] * n, dtype=float)
    df = pd.DataFrame({"Open": close, "High": close, "Close": close, "Volume": vol})
    df.loc[n - 1, "Open"] = close[n - 2] * 1.05   # 5% gap
    df.loc[n - 1, "Close"] = close[n - 2] * 1.06
    df.loc[n - 1, "Volume"] = 6_000_000           # 3x volume
    m = score(df)
    assert m["gap_%"] >= 4.9 and m["rvol"] == 3.0 and m["above_ema50"], m
    # steady uptrend gives RSI 100, so the hot-RSI guard must reject it
    assert not m["pass"], m
    # same setup without the gap must fail
    df.loc[n - 1, "Open"] = close[n - 2]
    assert not score(df)["pass"]
    assert score(df.iloc[:10]) is None
    # 15 min into today with 3x the volume of the same 15 min on past days -> rvol 3,
    # even though today's total is far below a full past day
    idx = pd.date_range("2026-01-05 09:30", periods=78, freq="5min")
    past = pd.DataFrame({"Volume": [100.0] * 78}, index=idx)
    today = pd.DataFrame({"Volume": [300.0] * 3},
                         index=pd.date_range("2026-01-06 09:30", periods=3, freq="5min"))
    assert intraday_rvol(pd.concat([past, today])) == 3.0
    assert intraday_rvol(past) is None
    assert score(df, rvol=0.5)["rvol"] == 0.5
    # VWAP above price blocks a pass; trend and 52-week-high distance are reported
    df.loc[n - 1, "Open"] = close[n - 2] * 1.05
    df["High"] = df["Close"]
    base = score(df, rvol=3.0)
    assert base["trend"] == "UP" and base["hi52_%"] == 0.0 and base["above_vwap"] is None
    assert score(df, rvol=3.0, vwap=99.0)["above_vwap"] is False
    assert not score(df, rvol=3.0, vwap=99.0)["pass"]
    bars = pd.DataFrame({"High": [11.0, 13.0], "Low": [9.0, 11.0], "Close": [10.0, 12.0],
                         "Volume": [100.0, 300.0]},
                        index=pd.date_range("2026-01-06 09:30", periods=2, freq="5min"))
    assert today_vwap(bars) == 11.5
    # a passing setup (RSI ~60-70 from a choppy uptrend), then the same with too little money traded per day
    steps = [0.3 if i % 2 else -0.2 for i in range(n)]
    c2 = pd.Series(20 + pd.Series(steps).cumsum(), dtype=float)
    ok = pd.DataFrame({"Open": c2, "High": c2, "Close": c2, "Volume": pd.Series([2_000_000.0] * n)})
    ok.loc[n - 1, "Open"] = c2[n - 2] * 1.05
    ok.loc[n - 1, "Close"] = ok.loc[n - 1, "High"] = c2[n - 2] * 1.055
    good = score(ok, rvol=3.0, vwap=1.0)
    assert good["pass"] and 55 <= good["rsi"] <= 80, good
    thin = ok.copy(); thin["Volume"] = 1_000_000.0  # 1M shares x ~$24 = $24M/day passes; at ~$14.5 it is $14.5M and fails
    assert score(thin, rvol=3.0, vwap=1.0)["pass"]
    thin[["Open", "High", "Close"]] = thin[["Open", "High", "Close"]] * 0.6
    assert not score(thin, rvol=3.0, vwap=0.6)["pass"]
    # 5-day run: measured up to yesterday's close, and a run above MAX_RUN_5D blocks a pass
    assert abs(good["run5_%"] - (c2[n - 2] / c2[n - 7] - 1) * 100) < 0.06, good
    global MAX_RUN_5D
    keep, MAX_RUN_5D = MAX_RUN_5D, good["run5_%"] - 0.1
    assert not score(ok, rvol=3.0, vwap=1.0)["pass"]
    MAX_RUN_5D = keep
    print("self-test OK")


if __name__ == "__main__":
    args = sys.argv[1:]
    if args == ["--test"]:
        _self_test()
    else:
        tickers = [a.upper() for a in args] or WATCHLIST + movers()
        scan(list(dict.fromkeys(tickers)))  # dedupe, keep order
