"""Plans next to the breakout scan.

    python night.py dip 100              # before the open: tonight's orders with $100 in cash (chip fund USD + strong stocks after a dip)
    python night.py dip 40 USD=1.4 NVDA=0.05@2026-12-29   # the same when shares are held: how many, and for a stock the day it was bought
    python night.py panic                # from 8:57 New York: has the market fallen enough tonight, and what to buy right after the open
    python night.py overnight            # from 11:20 New York: the 3 strongest big stocks, to hold until tomorrow's open
    python night.py refresh              # every 3 months: a new liquid_stocks.txt
    python night.py --test               # self-check (no internet)

Not investment advice. Test results are in the momentum-trading skill.
"""
import datetime as dt
import functools
import math
import operator
import pathlib
import sys
import time
from unittest import mock

import pandas as pd
import requests

from watch import NY

# shortcut: fixed list of the companies that trade >= $30M a day, biggest first; `refresh` rewrites it every 3 months
LIST = pathlib.Path(__file__).with_name("liquid_stocks.txt")
FUND = "USD"  # ProShares Ultra Semiconductors, 2x chip stocks (not dollars); SOXL until 29 Dec 2026, but Webull refuses 3x funds for this account
KEYS = ["QQQ", "SMH", "TIP", FUND]  # the dip plan does not work without the prices of these four
WHOLE_ONLY = ["COIN"]  # Webull takes no order for a part of these shares (get_instruments: fractionable false; 1 of the 301 biggest on 29 Dec 2026)
HALF, STOCK, EXTRA = 0.5, 0.2, 0.07  # of the pot: what the chip fund keeps while chips rise, a stock after a dip, an extra trade
LEAST, DRIFT = 0.05, 0.08  # of the pot: a smaller order is not worth it; the chip fund is left alone while it is this close to its half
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


def dip_plan(c, v, cash, held, skip=()):
    """Tonight's orders from the daily closes and volumes up to yesterday (c also holds QQQ, SMH, TIP) and from what the account really holds:
    cash in dollars, held = {ticker: (shares, the day it was bought, a price in case c has none)}. Nothing is remembered from other nights, so an order that failed is planned again.
    An order is (side, ticker, amount, dollars at the last close). The amount is shares for a sale, dollars for a buy, inf for all there is."""
    q, chips, tip, last = c["QQQ"], c["SMH"].ffill(), c["TIP"].ffill(), c.ffill().iloc[-1]
    fell, rates_ok = q.diff() < 0, tip >= tip.shift(60)  # TIP falls when interest rates after inflation rise
    began = fell & ~fell.shift(fill_value=False)  # inside a run of falls the rates of its first night count
    all_in = {"QQQ fell last night": fell, "interest rates were fine when this run of falls began": rates_ok.where(began | ~fell).ffill().eq(True)}
    half = {"chips are over their 200-day average": chips > chips.rolling(200).mean(), "interest rates are fine now": rates_ok}
    c = c.drop(columns=["QQQ", FUND, "TIP", "SMH", "^VIX"], errors="ignore")
    v, move = v[c.columns], c.diff()
    up, down = (m.clip(lower=0).ewm(alpha=0.5, min_periods=5).mean() for m in (move, -move))
    traded, bounced = (c * v).rolling(20, min_periods=16).mean(), c > c.rolling(5, min_periods=4).mean()
    rise, rsi = c / c.shift(126), 100 * up / (up + down)
    tests = {
        "trade $500M+ a day": traded >= 500e6,
        "cost $6.67+": c >= 6.67,
        "are not over their 5-day average": ~bounced,
        "are sold in parts at Webull": (c > 0) & ~c.columns.isin([*WHOLE_ONLY, *skip]),
        "have an RSI(2) under 15": rsi < 15,
        "rose 30%+ in 6 months (50%+ while QQQ is over its close of 3 days before)": rise.ge((q > q.shift(3)).map({False: 1.3, True: 1.5}), axis=0),
    }
    *basic, oversold, risen = tests.values()
    usable = functools.reduce(operator.and_, basic)
    small_dip = usable & (rsi < 50) & (rise > 0)  # for nights that would have no order; rise is empty in a stock's first 6 months
    day = (c / c.shift(1) - 1).where(traded.shift(1).rank(axis=1, ascending=False) <= 200)
    strong = (day.where(rise.shift(1) >= 1.3).mean(axis=1) - day.mean(axis=1)).rolling(5).sum().iloc[-1] * 100  # the strong stocks as a group against all big stocks, 5 days

    worth = {t: n * last.get(t, price) for t, (n, _, price) in held.items()}
    worth = {t: x for t, x in worth.items() if x >= 1 or t != FUND}  # crumbs of the fund wait for its next round
    pot = cash + sum(worth.values())
    since = {t: (int((c.index >= pd.Timestamp(held[t][1])).sum()), t in c and bool(bounced[t].iloc[-1])) for t in worth if t != FUND}  # (nights held, over its 5-day average)
    sell = [t for t, (nights, over) in since.items() if over or nights >= 10]
    orders, free, least = [("SELL", t, math.inf, worth[t]) for t in sell], cash + sum(worth[t] for t in sell), max(LEAST * pot, 1)
    now = lambda checks: {k: bool(x.iloc[-1]) for k, x in checks.items()}
    all_in, half = now(all_in), now(half)
    fund, keep = worth.get(FUND, 0), HALF * pot * all(half.values())
    if all(all_in.values()):
        if free >= least:
            orders, free = [*orders, ("BUY", FUND, math.inf, free)], 0
    elif fund and not keep:
        orders, free = [*orders, ("SELL", FUND, math.inf, fund)], free + fund
    elif fund - keep > DRIFT * pot:
        orders, free = [*orders, ("SELL", FUND, held[FUND][0] * (1 - keep / fund), fund - keep)], free + fund - keep
    elif keep - fund > DRIFT * pot and free >= least:
        spend = min(keep - fund, free)
        orders, free = [*orders, ("BUY", FUND, spend, spend)], free - spend
    best = lambda m: [*traded.iloc[-1][m.iloc[-1]].drop([*held], errors="ignore").nlargest(1).index]
    stock = {"the strong stocks fell as a group": bool(strong < 0), "money is free": bool(free >= least)}
    buy, size = best(usable & oversold & risen) if all(stock.values()) else [], STOCK
    if not buy and all(o[3] < 1 for o in orders) and free >= least:  # an extra trade: a strong stock, or else any big one
        buy, size = best(small_dip & (rise >= 1.3)) or best(small_dip), EXTRA
    orders += [("BUY", t, min(size * pot, free), min(size * pot, free)) for t in buy]

    ok = pd.concat({k: x.iloc[-1] for k, x in tests.items()}, axis=1)
    big = lambda m: [*traded.iloc[-1][m].nlargest(5).index]
    near = {t: ok.columns[~ok.loc[t]][0] for t in big(ok.iloc[:, 0] & (ok.sum(axis=1) == len(tests) - 1))}  # they miss one test only
    why = {"all": all_in, "half": half, "stock": stock, "funnel": ok.cumprod(axis=1).sum().to_dict(), "passed": big(ok.all(axis=1)), "near": near, "held": since}
    return {"orders": orders, "extra": bool(buy) and size == EXTRA, "hold": [t for t in worth if ("SELL", t, math.inf) not in {o[:3] for o in orders}], "pot": pot, "cash": cash, "strong": strong, "held": held, "last": last, "why": why}


def report(p):
    """The plan in words, for the nightly email"""
    yes = lambda checks: ", ".join(f"{k}: {'YES' if ok else 'NO'}" for k, ok in checks.items())
    price = lambda t: f"(last close {p['last'][t]:.2f})" if t in p["last"] else "(no price any more)"
    why, n = p["why"], {t: x[0] for t, x in p["held"].items()}
    lines = [f"POT ${p['pot']:.2f}, of it ${p['cash']:.2f} in cash"]
    for side, t, amount, dollars in p["orders"]:
        what = {("SELL", True): f"all {n.get(t, 0):g} shares, about", ("SELL", False): f"{amount:.4f} of {n.get(t, 0):g} shares, about", ("BUY", True): "all the free money, about", ("BUY", False): "for"}[side, amount == math.inf]
        lines += [f"{side} {t}: {what} ${dollars:.2f} {price(t)}{' (extra trade)' if side == 'BUY' and t != FUND and p['extra'] else ''}"]
    return "\n".join([
        *lines, *(["NO ORDERS TONIGHT"] if not p["orders"] else []),
        *(f"HOLD {t}: {n[t]:g} shares {price(t)}" for t in p["hold"]),
        f"CHECK all the free money goes into {FUND} when both are YES: {yes(why['all'])}",
        f"CHECK {FUND} keeps half of the pot when both are YES: {yes(why['half'])}",
        f"CHECK a dipped stock is bought when both are YES: {yes(why['stock'])}",
        f"CHECK {', then '.join(f'{k} {x}' for x, k in why['funnel'].items())}: {', '.join(why['passed']) or 'none'}",
        f"CHECK one test missing: {', '.join(f'{t} ({k}: NO)' for t, k in why['near'].items()) or 'none'}",
        f"CHECK held stocks: {', '.join(f'{t} {k} of 10 nights, over its 5-day average: {"YES" if over else "NO"}' for t, (k, over) in why['held'].items()) or 'none'}"])


def all_pages(ask, pauses=(5, 20, 60)):
    """ask(offset) gives up to 250 rows. Yahoo refuses now and then (429, or 401 right after one), so wait and ask again."""
    rows, page, left = [], [None] * 250, [*pauses]
    while len(page) == 250:
        try:
            page = ask(len(rows))
        except Exception:
            if not left:
                raise
            time.sleep(left.pop(0))
            continue
        rows += page
    return rows


def biggest(rows):
    """Yahoo's screener rows: the tickers that trade >= $30M a day, biggest first."""
    get = lambda r, k: r.get(k) or 0  # a new listing has no 3-month volume yet
    worth = {r["symbol"]: get(r, "regularMarketPrice") * max(get(r, "averageDailyVolume3Month"), get(r, "averageDailyVolume10Day")) for r in rows}
    return sorted((t for t in worth if worth[t] >= 30e6), key=worth.get, reverse=True)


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


def listed(n=None):
    return LIST.read_text().split()[:n]


def trading_days(d):
    """Without US holidays: on some of them Yahoo has a row in which only ^VIX has a price."""
    return d[d["Close"].notna().mean(axis=1) > 0.5]


def daily(names, period):
    """Daily bars up to yesterday."""
    d = bars(names, period=period, interval="1d")
    d = trading_days(d[d.index.date < dt.datetime.now(NY).date()])  # today's bar is unfinished
    return d.loc[:, d.columns.get_level_values(1).isin(d["Close"].iloc[-1].dropna().index)]


def today(tickers, pauses=(5, 10), **kw):
    """Today's 1-minute bars: (opening prices, latest prices), or (None, None) if there are none yet."""
    d = bars(tickers, pauses, period="1d", interval="1m", **kw)
    d = d[d.index.tz_convert(NY).date == dt.datetime.now(NY).date()] if len(d) else d
    return (d["Open"].bfill().iloc[0], d["Close"].ffill().iloc[-1]) if len(d) else (None, None)


def wait(hhmmss):
    end = dt.datetime.combine(dt.datetime.now(NY).date(), dt.time.fromisoformat(hhmmss), NY)
    while (left := (end - dt.datetime.now(NY)).total_seconds()) > 0:
        time.sleep(min(left, 10))  # one long sleep would end late if the machine is put to sleep meanwhile


def panic():
    s = history(daily(listed(), "3mo"))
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


def alpaca(path, **query):
    """Alpaca's free market data, the second price source. The key is added on the way out, it is not in this program."""
    r = requests.get(f"https://data.alpaca.markets/v2/stocks/{path}", params=query, timeout=30)
    r.raise_for_status()
    return r.json()


def second(names):
    """(closes, volumes) up to yesterday from the second source"""
    today, both = dt.datetime.now(NY).date(), []
    for tickers, adjustment in ((names, "split"), (KEYS[:3], "all")):
        rows, page = [], None
        while page or not rows:
            d = alpaca("bars", symbols=",".join(tickers).replace("-", "."), timeframe="1Day", start=today - dt.timedelta(420), end=f"{today - dt.timedelta(1)}T23:59:59Z", adjustment=adjustment, feed="sip", limit=10000, page_token=page)
            rows, page = rows + [(t.replace(".", "-"), pd.Timestamp(b["t"][:10]), b["c"], b["v"]) for t, x in d["bars"].items() for b in x], d["next_page_token"]
            if not rows:
                raise ValueError("no prices")
        both += [pd.DataFrame(rows, columns=["t", "day", "Close", "Volume"]).pivot(index="day", columns="t")]
    d, whole = both
    return d["Close"].assign(**{t: whole["Close"][t] for t in KEYS[:3]}), d["Volume"]


def dip_prices(names):
    """(closes, volumes, where they are from). Yahoo's, checked against the second source; all of the second source's if Yahoo is late or has holes."""
    names, why = [*dict.fromkeys([*names, *KEYS])], ""
    try:
        check = second(KEYS)[0][KEYS].dropna()
    except Exception:
        check = None
    try:
        d = daily([*names, "^VIX"], "2y")
        c, v = d["Close"].assign(**{t: d["Adj Close"][t] for t in KEYS[:3] if t in d["Adj Close"]}), d["Volume"]  # adjusted: a dividend is not a fall
        missing = [t for t in names if t not in c]
        if {*missing} & {*KEYS} or len(missing) > 0.05 * len(names):
            why = f"has no close of {len(missing)} of {len(names)} tickers"
        elif check is not None and c.index[-1] < check.index[-1]:
            why = "is a day late"
    except Exception as e:
        why = f"does not answer ({type(e).__name__})"
    if why and check is None:
        sys.exit(f"NO PRICES: Yahoo {why}, and the second source does not answer")
    if why:
        return *second(names), f"all from the second source, because Yahoo {why}"
    if check is None or check.index[-1] < c.index[-1]:
        return c, v, "Yahoo alone, the second source has no close of the last day"
    yahoo, other = ((x[KEYS].ffill().iloc[-1] / x[KEYS].ffill().iloc[-2] - 1) * 100 for x in (c, check))
    far = ((yahoo - other).abs() > 0.5).any()  # in ten years the two were never that far apart
    return c, v, f"{'THE SOURCES DISAGREE' if far else 'two sources agree'}: {', '.join(f'{t} {yahoo[t]:+.2f}% and {other[t]:+.2f}%' for t in KEYS)}"


def dip(cash, *shares):
    held = {}
    for x in shares:
        t, n = x.split("=")
        n, _, day = n.partition("@")
        held[t] = (float(n), day or dt.datetime.now(NY).date(), 0)
    c, v, source = dip_prices([*listed(700), *held])
    print(market(c), report(dip_plan(c, v, float(cash), held)), f"CHECK prices: {source}", sep="\n")


def market(c):
    """What the closes say, in one line"""
    move, vix = lambda t, n: (c[t].dropna().iloc[-1] / c[t].dropna().iloc[-1 - n] - 1) * 100, c["^VIX"].dropna().iloc[-1] if "^VIX" in c else math.nan
    average = c["SMH"].rolling(200).mean().iloc[-1]
    return f"QQQ closed {move('QQQ', 1):+.2f}% on {c.index[-1]:%a %d %b}, VIX {vix:.1f}, TIP {move('TIP', 60):+.1f}% in 60 days, chips (SMH) {(c['SMH'].iloc[-1] / average - 1) * 100:+.0f}% against their 200-day average, prices of {len(c.columns)} tickers"


def refresh():
    import yfinance as yf
    is_ = yf.EquityQuery
    us = is_("and", [is_("eq", ["region", "us"]), is_("is-in", ["exchange", "NMS", "NYQ", "NGM", "NCM", "ASE"]), is_("gte", ["intradaymarketcap", 1e8])])
    rows = all_pages(lambda n: yf.screen(us, size=250, offset=n, sortField="intradaymarketcap", sortAsc=False)["quotes"])
    old, new = listed(), biggest(rows)
    came, went = [t for t in new[:700] if t not in old[:700]], [t for t in old[:700] if t not in new]
    print(f"{len(rows)} companies, {len(new)} trade >= $30M a day (old list {len(old)}). New among the 700 biggest: {len(came)}: {' '.join(came[:20])}. Gone: {len(went)}: {' '.join(went[:20])}", flush=True)
    if len(went) > 50:
        return print("KEPT the old list: Yahoo's answer looks incomplete")
    LIST.write_text("".join(" ".join(new[k:k + 20]) + "\n" for k in range(0, len(new), 20)))
    print("WROTE the new list")


def overnight():
    d = daily(listed(1000), "6mo")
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
    # dip: 260 evenings of prices; UP, UP2 and BIG jumped 85 evenings ago, UP and UP2 dipped on the last evening but 2
    days = pd.date_range("2026-01-01", periods=260, freq="B")
    c = pd.DataFrame({"QQQ": 100.0, "BIG": 100.0, "UP": 100.0, "UP2": 100.0, "FLAT": 100.0, "TIP": 100.0, "SMH": 100.0, FUND: 40.0, "^VIX": 15.0}, index=days)
    for t, last in {"UP": 170, "UP2": 160, "BIG": 160}.items():
        c.loc[days[175:], t] = [last + k * 0.1 for k in range(85)]
    c.loc[days[-4], ["UP", "UP2"]] *= 0.95
    c.loc[days[-3], ["UP", "UP2"]] *= 0.9
    v = c * 0 + [9e6, 9e6, 5e6, 4e6, 9e6, 0, 0, 9e8, 0]

    def plan(c, cash=100.0, skip=(), **held):
        p = dip_plan(c, v.reindex(index=c.index, columns=c.columns), cash, held, skip)
        assert "None" not in (said := report(p)) and "nan" not in said, said
        return p, [(side, t, round(n, 4)) for side, t, n, _ in p["orders"]]

    # the chip fund follows QQQ and what the account really holds. 2.5 shares are $100
    fund, was, every = c[["QQQ", "FLAT", "TIP", "SMH", FUND]], days[-3], math.inf
    chips, rates = {"SMH": [100.0] * 200 + [130.0] * 55 + [120.0] * 5}, {"TIP": [100.0] * 257 + [99.0] * 3}
    for last3, more, cash, shares, out in (
        ((100, 101, 99), {}, 100, 0, [("BUY", FUND, every)]),  # the first fall: all the free money
        ((100, 99, 98), {}, 100, 0, [("BUY", FUND, every)]),  # it fell again and nothing is held: the order of the night before had failed
        ((100, 99, 98), {}, 0, 2.5, []),  # it fell again: hold
        ((100, 99, 98), {}, 30, 2.5, [("BUY", FUND, every)]),  # money that was paid in goes the same way
        ((100, 99, 99.5), {}, 0, 2.5, [("SELL", FUND, every)]),  # it closed up
        ((99, 99.5, 101), {}, 0, 2.5, [("SELL", FUND, every)]),  # up again and still held: the sale of the night before had failed
        ((100, 101, 101), {}, 100, 0, []),
        ((100, 101, 102), chips, 0, 2.5, [("SELL", FUND, 1.25)]),  # chips are over their 200-day average: half of the pot stays
        ((100, 101, 102), chips, 100, 0, [("BUY", FUND, 50)]),
        ((100, 101, 102), chips, 55, 1.125, []),  # 45% is close enough to half
        ((100, 101, 102), chips, 40, 1.5, [("SELL", FUND, 0.25)]),
        ((100, 101, 102), chips, 70, 0.75, [("BUY", FUND, 20)]),
        ((100, 101, 99), chips, 50, 1.25, [("BUY", FUND, every)]),  # a fall: the other half goes in too
        ((100, 101, 99), rates, 100, 0, []),  # interest rates rise: no chip fund, and no half of it either
        ((100, 101, 102), chips | rates, 0, 2.5, [("SELL", FUND, every)]),
        ((100, 99, 98), {"TIP": [100.0] * 259 + [99.0]}, 0, 2.5, []),  # rates count on the first night of a run of falls
        ((100, 101, 99), {}, 5, 2.5, []),  # under 5% of the pot is not worth an order
        ((99, 100, 101), {}, 10, 0.02, []),  # crumbs under $1 are not worth a sale
        ((100, 101, 99), {}, 0.7, 0.25, []),  # nor a buy, although it is 7% of the pot
    ):
        x = fund.assign(**more)
        x.iloc[-3:, 0] = last3
        p, orders = plan(x, float(cash), **({FUND: (shares, was, None)} if shares else {}))
        assert orders == out, (last3, [*more], cash, shares, orders)
        assert round(p["pot"], 2) == round(cash + (shares * 40 if shares * 40 >= 1 else 0), 2)
    assert p["orders"] == [] and "NO ORDERS TONIGHT" in report(p)
    x = fund.assign(**chips)
    x.iloc[-3:, 0] = (100, 101, 102)
    assert plan(x, 0.0, **{FUND: (2.5, was, None)})[0]["orders"][0][3] == 50  # what the sale brings at the last close, in dollars

    # a strong, heavily traded stock is bought after a dip with a fifth of the pot, and sold once it is back over its 5-day average or after 10 nights
    dip = c.iloc[:-2]
    first, orders = plan(dip)
    assert (orders, first["extra"]) == ([("BUY", "UP", 20)], False), first  # BIG did not dip, FLAT never rose, UP2 is traded less
    assert plan(dip, 200.0)[1] == [("BUY", "UP", 40)]
    assert plan(dip, skip=["UP"])[1] == [("BUY", "UP2", 20)]  # left out tonight, for example because it is being bought out
    assert plan(dip, 12.0, FLAT=(0.88, days[-4], None))[1] == [("BUY", "UP", 12)]  # less than a fifth is left
    assert plan(dip, 4.0, FLAT=(0.96, days[-4], None))[1] == []  # under 5% is left
    assert dip_plan(dip, v.loc[dip.index] / 2, 100.0, {}, ["UP"])["orders"] == []  # UP2 with $320M a day
    slower = c.iloc[:-1].copy()
    slower.loc[days[-2], ["UP", "UP2"]] = [165.0, 155.0]  # a little up again: still under its 5-day average, but RSI(2) is over 15
    assert plan(slower)[1] == [("BUY", "UP", 7)]
    coin = dip.rename(columns={"UP": "COIN"})
    assert dip_plan(coin, v.rename(columns={"UP": "COIN"}).loc[coin.index], 100.0, {})["orders"][0][1] == "UP2"  # Webull sells no part of a COIN share: the next stock
    assert first["strong"] < 0 < plan(c.iloc[:-5])[0]["strong"]  # the strong ones fell just now; before that they rose more than FLAT
    p, orders = plan(dip, 80.0, UP=(0.13, days[-4], None))
    assert [o[:2] for o in orders] == [("BUY", "UP2")], orders  # UP is held already: the next one
    after = c.iloc[:-1]  # both stocks are back over their 5-day average
    p, orders = plan(after, 80.0, UP=(0.13, days[-2], None))
    assert orders == [("SELL", "UP", every)] and p["hold"] == [] and p["why"]["held"] == {"UP": (1, True)}, p  # and no extra trade, there is an order
    assert plan(dip, 0.0, FLAT=(1.0, days[-12], None))[1][0] == ("SELL", "FLAT", every)  # 10 nights
    assert plan(dip, 0.0, FLAT=(1.0, days[-11], None))[1] == []  # 9 nights
    assert plan(slower, FLAT=(0.005, days[-12], None))[1] == [("SELL", "FLAT", every), ("BUY", "UP", 7.035)]  # the crumbs of a half-filled order are sold too, and do not stand in the way of the extra trade
    fall = c.copy()
    fall.iloc[-3:, 0] = (100, 101, 99)
    p, orders = plan(fall, 10.0, UP=(0.5, days[-3], None))
    assert orders == [("SELL", "UP", every), ("BUY", FUND, every)] and round(p["orders"][1][3], 2) == round(10 + 0.5 * c["UP"].iloc[-1], 2), p  # the sale comes first, its money goes into the fund
    p, orders = plan(dip, 50.0, GONE=(1.0, days[-5], 50.0))  # no prices any more: it counts with the broker's price and is kept, for 10 nights at most
    assert (round(p["pot"]), p["hold"], orders) == (100, ["GONE"], [("BUY", "UP", 20)]), p
    assert ("SELL", "GONE", every) in plan(dip, 50.0, GONE=(1.0, days[-13], 50.0))[1]

    # the checklist: how many stocks are left after each test, and every yes or no behind the night's orders
    assert [*first["why"]["funnel"].values()] == [4, 4, 3, 3, 2, 2] and (first["why"]["passed"], first["why"]["near"]) == (["UP", "UP2"], {}), first
    assert [[*first["why"][k].values()] for k in ("all", "half", "stock")] == [[False, True], [False, True], [True, True]], first
    up = x.copy()
    up.iloc[-1, 0] = 99
    assert [[*plan(up, 0.0, **{FUND: (2.5, was, None)})[0]["why"][k].values()] for k in ("all", "half", "stock")] == [[True, True], [True, True], [False, False]]
    # two price sources: Yahoo's, checked against the second one; the second one's if Yahoo has none, is late or has holes
    names, dates = [f"S{k}" for k in range(39)] + ["BRK-B"], pd.date_range("2026-12-01", periods=20, freq="B")
    good = pd.DataFrame({t: [50.0 + k % 3 for k in range(20)] for t in [*names, *KEYS]}, index=dates)
    asked = []

    def yahoo(c):
        return lambda names, period: pd.concat({"Close": c.assign(**{"^VIX": 15.0}), "Adj Close": c - 1, "Volume": c * 1000}, axis=1)

    def second_source(c, pages=2):
        def answer(path, symbols, adjustment, page_token=None, **q):
            asked.append(adjustment)
            assert path == "bars" and q["timeframe"] == "1Day" and "-" not in symbols
            part = c[[t.replace(".", "-") for t in symbols.split(",") if t.replace(".", "-") in c]] - (adjustment == "all")
            k = int(page_token or 0)
            rows = {t.replace("-", "."): [{"t": f"{day:%Y-%m-%d}T05:00:00Z", "c": x, "v": x * 1000} for day, x in part[t].iloc[k * 10:k * 10 + 10].items()] for t in part}
            return {"bars": rows, "next_page_token": str(k + 1) if k + 1 < pages else None}
        return answer
    jump = lambda t, by: good.assign(**{t: [*good[t][:-1], good[t].iloc[-1] * by]})
    broken = lambda *a, **k: 1 / 0
    for first, other, said, source in (
        (yahoo(good), second_source(good), "two sources agree", "Yahoo"),
        (yahoo(jump("QQQ", 1.01)), second_source(good), "THE SOURCES DISAGREE", "Yahoo"),
        (yahoo(jump("SMH", 0.98)), second_source(good), "THE SOURCES DISAGREE", "Yahoo"),
        (yahoo(jump("S3", 1.5)), second_source(good), "two sources agree", "Yahoo"),
        (yahoo(good.drop(columns=["S3"])), second_source(good), "two sources agree", "Yahoo"),  # one of 44 is missing
        (yahoo(good.drop(columns=names[:4])), second_source(good), "4 of 44 tickers", "second"),
        (yahoo(good.drop(columns=["SMH"])), second_source(good), "1 of 44 tickers", "second"),
        (yahoo(good.iloc[:-1]), second_source(good), "a day late", "second"),
        (broken, second_source(good), "ZeroDivisionError", "second"),
        (yahoo(good), broken, "Yahoo alone", "Yahoo"),
        (yahoo(good), second_source(good.drop(columns=["TIP"])), "Yahoo alone", "Yahoo"),
        (yahoo(good), second_source(good.iloc[:-1]), "Yahoo alone", "Yahoo"),
        (broken, broken, None, None),
        (yahoo(good.drop(columns=["SMH"])), broken, None, None),
    ):
        with mock.patch.dict(globals(), daily=first, alpaca=other):
            try:
                got, vol, text = dip_prices([*names, FUND])
            except SystemExit as e:
                assert said is None and "NO PRICES" in str(e), (said, e)
                continue
        assert said and said in text and got.index[-1] == dates[-1] and {*KEYS} <= {*got.columns} and ("^VIX" in got) == (source == "Yahoo"), (said, text)
        assert got["BRK-B"].iloc[-1] == 51 and vol["BRK-B"].iloc[-1] == 51000 and got["QQQ"].iloc[-1] < 51 and got[FUND].iloc[-1] == 51, text  # QQQ with its dividends, the others as they traded
    assert {*asked} == {"split", "all"}
    assert "VIX" in market(pd.concat([good] * 4)[KEYS])  # the second source has no VIX: nothing breaks

    # a US holiday: Yahoo has a row with ^VIX only, and the fall of the day after it must not get lost
    prices = pd.concat({"Close": pd.DataFrame({"QQQ": [100.0, None, 99.0], "UP": [1.0, None, 2.0], "^VIX": [15.0, 16.0, 17.0]})}, axis=1)
    assert [*trading_days(prices)["Close"]["QQQ"]] == [100.0, 99.0]
    # wait: the machine is put to sleep for 40 minutes meanwhile, the wait ends at its time all the same
    clock, naps = [dt.datetime(2026, 12, 30, 8, 41, tzinfo=NY)], []

    def nap(seconds):
        naps.append(seconds)
        clock[0] += dt.timedelta(seconds=seconds, minutes=40 if len(naps) == 5 else 0)
    fake = mock.Mock(wraps=dt, datetime=mock.Mock(wraps=dt.datetime, now=lambda tz: clock[0]))
    with mock.patch.dict(globals(), dt=fake), mock.patch.object(time, "sleep", nap):
        wait("09:35:00")
        assert f"{clock[0]:%H:%M:%S}" == "09:35:00" and len(naps) > 5, (clock, len(naps))
        wait("09:30:00")  # it is later already
        assert f"{clock[0]:%H:%M:%S}" == "09:35:00"
    # refresh: the list is ordered by money traded
    row = lambda t, price, **vol: {"symbol": t, "regularMarketPrice": price, **vol}
    rows = [row("THIN", 10.0, averageDailyVolume3Month=1e6, averageDailyVolume10Day=1e6), row("MID", 50.0, averageDailyVolume3Month=1e6, averageDailyVolume10Day=0), row("NEW", 100.0, averageDailyVolume10Day=2e6)]
    assert biggest(rows) == ["NEW", "MID"]
    pages, answers = {0: [{}] * 250, 250: [{}] * 3}, ["refused", "page", "refused", "page"]
    ask = lambda offset: pages[offset] if answers.pop(0) == "page" else 1 / 0
    assert len(all_pages(ask, (0, 0))) == 253
    # extra trades, 7% of the pot, only on a night without another order
    c = c.iloc[:-2].drop(columns=["BIG", "UP2"])
    c.loc[days[175]:, "UP"] *= 0.85  # up 36% in 6 months: enough only while the market is not rising
    assert plan(c)[1] == [("BUY", "UP", 20)]
    c.iloc[-1, 0] = 101
    p, orders = plan(c)
    assert orders == [("BUY", "UP", 7)] and p["extra"] and "extra trade" in report(p), p  # not a normal trade any more, but the night has no other order
    assert p["why"]["near"] == {"UP": [*p["why"]["funnel"]][-1]}, p  # it misses the last test only: up 50% in 6 months
    assert plan(c, 50.0, **{FUND: (1.0, days[-3], None)})[1] == [("SELL", FUND, every)]  # the night has an order: no extra trade
    c.loc[days[-4]:, "FLAT"] = 98.0
    assert plan(c)[1] == [("BUY", "UP", 7)]  # FLAT dipped too and is traded more, but a strong stock comes first
    none = c.assign(UP=[100 + k * 0.1 for k in range(len(c))])
    assert plan(none)[1] == [("BUY", "FLAT", 7)]  # no strong stock fits: any big one that dipped
    assert plan(none.assign(FLAT=c["FLAT"].where(c.index >= days[175])))[1] == []  # on the market for less than 6 months
    c.iloc[-1, 0] = 99
    assert plan(c)[1] == [("BUY", FUND, every)]  # the fund took all the money
    c.iloc[-3:, 0] = (98, 98, 99)
    assert plan(c)[1] == [("BUY", "UP", 20)]  # QQQ is below its close of 3 days ago: up 36% is enough for a normal trade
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
    {"dip": lambda: dip(*sys.argv[2:]), "panic": panic, "overnight": overnight, "refresh": refresh, "--test": _self_test}[sys.argv[1]]()
