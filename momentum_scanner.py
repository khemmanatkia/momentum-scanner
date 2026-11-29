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

MIN_GAP = 3.0         # % gap vs yesterday's close
MIN_RVOL = 2.0        # today's volume / 20-day average
MIN_AVG_VOL = 1_000_000


def rsi(close, n=14):
    d = close.diff()
    up = d.clip(lower=0).ewm(alpha=1 / n, adjust=False).mean()
    down = (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False).mean()
    return 100 - 100 / (1 + up / down)


def score(df):
    """df: daily OHLCV, last row = today. Returns dict of metrics or None if not enough data."""
    if len(df) < 51:
        return None
    c, v = df["Close"], df["Volume"]
    avg_vol = v.iloc[-21:-1].mean()
    m = {
        "price": round(c.iloc[-1], 2),
        "gap_%": round((df["Open"].iloc[-1] / c.iloc[-2] - 1) * 100, 2),
        "rvol": round(v.iloc[-1] / avg_vol, 2) if avg_vol else 0,
        "avg_vol": int(avg_vol),
        "above_ema20": c.iloc[-1] > c.ewm(span=20).mean().iloc[-1],
        "above_ema50": c.iloc[-1] > c.ewm(span=50).mean().iloc[-1],
        "rsi": round(rsi(c).iloc[-1], 1),
    }
    m["pass"] = (m["gap_%"] >= MIN_GAP and m["rvol"] >= MIN_RVOL and m["avg_vol"] >= MIN_AVG_VOL
                 and m["above_ema20"] and m["above_ema50"] and 50 <= m["rsi"] <= 80)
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
    data = yf.download(tickers, period="6mo", interval="1d", group_by="ticker",
                       progress=False, auto_adjust=True, prepost=True)
    rows = []
    for t in tickers:
        try:
            m = score(data[t].dropna())
        except KeyError:
            m = None
        if m:
            rows.append({"ticker": t, **m})
    if not rows:
        print("No data — check internet connection or tickers.")
        return
    out = pd.DataFrame(rows).sort_values(["pass", "rvol"], ascending=False)
    print(out.to_string(index=False))
    hits = out[out["pass"]]
    print(f"\n{len(hits)} ticker(s) passed: {', '.join(hits['ticker']) or '-'}")
    print("Tip: wait 15-30 min after open, buy break of that range high, stop below its low.")


def _self_test():
    n = 60
    close = pd.Series([10 + i * 0.1 for i in range(n)], dtype=float)
    vol = pd.Series([2_000_000] * n, dtype=float)
    df = pd.DataFrame({"Open": close, "Close": close, "Volume": vol})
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
    print("self-test OK")


if __name__ == "__main__":
    args = sys.argv[1:]
    if args == ["--test"]:
        _self_test()
    else:
        tickers = [a.upper() for a in args] or WATCHLIST + movers()
        scan(list(dict.fromkeys(tickers)))  # dedupe, keep order
