"""Plans next to the breakout scan.

    python night.py dip 100              # before the open: what to buy, hold and sell tonight with a pot of $100 (chip fund USD + strong stocks after a dip)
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

import pandas as pd

from watch import NY

# shortcut: fixed list of the companies that trade >= $30M a day, biggest first; `refresh` rewrites it every 3 months
LIST = pathlib.Path(__file__).with_name("liquid_stocks.txt")
START = "2026-12-29"  # the dip plan's first night; its stocks are replayed from here, so nothing has to be stored
FUND = "USD"  # ProShares Ultra Semiconductors, 2x chip stocks (not dollars); SOXL until 29 Dec 2026, but Webull refuses 3x funds for this account
WHOLE_ONLY = ["COIN"]  # Webull takes no order for a part of these shares (get_instruments: fractionable false; 1 of the 301 biggest on 29 Dec 2026)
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


def dip_plan(c, v, start=START):
    """c, v: daily closes and volumes up to yesterday; c also holds QQQ and TIP. What to do tonight, found by replaying every night since start.
    The money is 5 parts: a stock takes 1, the chip fund all that are free (the user's choice, 29 Dec 2026)."""
    q, tip = c["QQQ"], c["TIP"].ffill()
    rates_ok = tip >= tip.shift(60)  # no chip fund while interest rates after inflation rise (TIP falls)
    c = c.drop(columns=["QQQ", FUND, "TIP", "^VIX"], errors="ignore")
    v, move, fell = v[c.columns], c.diff(), q.diff() < 0
    up, down = (m.clip(lower=0).ewm(alpha=0.5, min_periods=5).mean() for m in (move, -move))
    traded, bounced = (c * v).rolling(20, min_periods=16).mean(), c > c.rolling(5, min_periods=4).mean()
    rise, rsi = c / c.shift(126), 100 * up / (up + down)
    tests = {
        "trade $500M+ a day": traded >= 500e6,
        "cost $6.67+": c >= 6.67,
        "are not over their 5-day average": ~bounced,
        "are sold in parts at Webull": (c > 0) & ~c.columns.isin(WHOLE_ONLY),
        "have an RSI(2) under 15": rsi < 15,
        "rose 30%+ in 6 months (50%+ while QQQ is over its close of 3 days before)": rise.ge((q > q.shift(3)).map({False: 1.3, True: 1.5}), axis=0),
    }
    *basic, oversold, risen = tests.values()
    usable = functools.reduce(operator.and_, basic)
    dip = usable & oversold & risen
    small_dip = usable & (rsi < 50) & (rise > 0)  # for nights that would have no order; rise is empty in a stock's first 6 months
    strong_dip = small_dip & (rise >= 1.3)
    day = (c / c.shift(1) - 1).where(traded.shift(1).rank(axis=1, ascending=False) <= 200)
    strong = (day.where(rise.shift(1) >= 1.3).mean(axis=1) - day.mean(axis=1)).rolling(5).sum() * 100  # the strong stocks as a group against all big stocks, 5 days
    held, parts = {}, 0  # stock: (the night it was bought, the kind of trade); parts in the chip fund
    for i in range(c.index.searchsorted(pd.Timestamp(start)) - 1, len(c)):
        since = {t: (i - k, bool(bounced[t].iloc[i])) for t, (k, _) in held.items()}  # (nights held, over its 5-day average)
        sell = [t for t, (nights, over) in since.items() if over or nights >= 10]
        keep = {t: k for t, k in held.items() if t not in sell}
        fund = "NOTHING" if not parts else "HOLD" if fell.iloc[i] else "SELL"
        free = 5 - len(keep) - parts * (fund == "HOLD")
        fund_ok = {"QQQ fell last night": bool(fell.iloc[i]), "but not the night before": not fell.iloc[i - 1], "TIP is not lower than 60 days ago": bool(rates_ok.iloc[i]), "the fund is not held yet": not parts}
        want = free if all(fund_ok.values()) else 0
        if want:
            fund, free = "BUY", free - want
        parts = int(want or parts * (fund == "HOLD"))
        best = lambda m: [*traded.iloc[i][m.iloc[i]].drop([*held], errors="ignore").nlargest(1).index]
        kinds, kind = [x for _, x in keep.values()], "normal"
        stock_ok = {"the strong stocks fell as a group": bool(strong.iloc[i] < 0), "money is free": bool(free), "fewer than 4 are held": kinds.count("normal") < 4}
        buy = best(dip) if all(stock_ok.values()) else []
        if not (sell or buy or fund in ("BUY", "SELL")) and free:  # an extra trade: a strong stock, 2 at most, or else any big one
            kind, buy = "strong", best(strong_dip) if kinds.count("strong") < 2 else []
            if not buy:
                kind, buy = "big", best(small_dip)
        held = keep | {t: (i, kind) for t in buy}
    ok = pd.concat({k: x.iloc[-1] for k, x in tests.items()}, axis=1)
    big = lambda m: [*traded.iloc[-1][m].nlargest(5).index]
    near = {t: ok.columns[~ok.loc[t]][0] for t in big(ok.iloc[:, 0] & (ok.sum(axis=1) == len(tests) - 1))}  # they miss one test only
    why = {"fund": fund_ok, "stock": stock_ok, "funnel": ok.cumprod(axis=1).sum().to_dict(), "passed": big(ok.all(axis=1)), "near": near, "held": since}
    return {"fund": fund, "parts": parts, "sell": sell, "buy": buy, "extra": kind != "normal", "hold": [*keep], "strong": strong.iloc[-1], "why": why}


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


def same_position(c, v, old, new, start=START):
    """dip_plan() replays every night with today's list. Does it say the same is held tonight with both lists?"""
    a, b = (dip_plan(c[c.columns.intersection([*names, "QQQ", "TIP"])], v, start) for names in (old, new))
    return all((a[k], {*a["sell"], *a["hold"]}) == (b[k], {*b["sell"], *b["hold"]}) for k in ("fund", "parts"))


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
    left = (dt.datetime.combine(dt.datetime.now(NY).date(), dt.time.fromisoformat(hhmmss), NY) - dt.datetime.now(NY)).total_seconds()
    time.sleep(max(0, left))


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


def dip_prices(names):
    d = daily([*names, "QQQ", FUND, "TIP", "^VIX"], "2y")  # shortcut: 2 years reach back to START until mid-2028, then move START forward
    return d["Close"].assign(QQQ=d["Adj Close"]["QQQ"], TIP=d["Adj Close"]["TIP"]), d["Volume"]  # adjusted: a dividend is not a fall


def dip(pot):
    c, v = dip_prices(listed(700))
    p, vix, tip = dip_plan(c, v), c["^VIX"].dropna(), c["TIP"].dropna()
    print(f"QQQ closed {(c['QQQ'].iloc[-1] / c['QQQ'].iloc[-2] - 1) * 100:+.2f}% on {c.index[-1]:%a %d %b}, VIX {vix.iloc[-1]:.1f}, TIP {(tip.iloc[-1] / tip.iloc[-61] - 1) * 100:+.1f}% in 60 days, strong stocks {p['strong']:+.1f}% against all big stocks in 5 days")
    print(f"CHIP FUND {FUND}: {p['fund']}{f' {p['parts']} parts, ${p['parts'] * pot / 5:.2f}' if p['fund'] == 'BUY' else ''} (last close {c[FUND].iloc[-1]:.2f})")
    for what in ("sell", "buy", "hold"):
        print(f"{what.upper()} stocks: {', '.join(f'{t} (last close {c[t].iloc[-1]:.2f})' for t in p[what]) or 'none'}{f', ${pot / 5:.2f}' + ' (extra trade)' * p['extra'] if what == 'buy' and p['buy'] else ''}")
    why, names = p["why"], c.columns.intersection(listed(700))
    yes = lambda checks: ", ".join(f"{k}: {'YES' if ok else 'NO'}" for k, ok in checks.items())
    print(f"CHECK prices: {len(names)} of 700 stocks, last day {c.index[-1]:%a %d %b}")
    print(f"CHECK the chip fund is bought when all are YES: {yes(why['fund'])}")
    print(f"CHECK a dipped stock is bought when all are YES: {yes(why['stock'])}")
    print(f"CHECK {len(names)} stocks: {', then '.join(f'{n} {k}' for k, n in why['funnel'].items())}: {', '.join(why['passed']) or 'none'}")
    print(f"CHECK one test missing: {', '.join(f'{t} ({k}: NO)' for t, k in why['near'].items()) or 'none'}")
    print(f"CHECK held stocks: {', '.join(f'{t} {n} of 10 nights, over its 5-day average: {"YES" if over else "NO"}' for t, (n, over) in why['held'].items()) or 'none'}")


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
    if not same_position(*dip_prices({*old[:700], *new[:700]}), old[:700], new[:700]):
        return print("KEPT the old list: with the new one the plan would think something else is held; try again tomorrow")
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
    # dip: the chip fund follows the last two QQQ closes; a strong, heavily traded stock is bought after a dip and sold once it is back over its 5-day average
    days = pd.date_range("2026-01-01", periods=145, freq="B")
    c = pd.DataFrame({"QQQ": 100.0, "BIG": 100.0, "UP": 100.0, "UP2": 100.0, "FLAT": 100.0, "TIP": 100.0, "^VIX": 15.0}, index=days)
    for t, last in {"UP": 170, "UP2": 160, "BIG": 160}.items():
        c.loc[days[60:], t] = [last + k * 0.1 for k in range(85)]
    c.loc[days[-4], ["UP", "UP2"]] *= 0.95
    c.loc[days[-3], ["UP", "UP2"]] *= 0.9
    v = c * 0 + [9e6, 9e6, 5e6, 4e6, 9e6, 0, 0]
    for last3, act in {(100, 101, 99): ("BUY", 5), (100, 99, 98): ("HOLD", 5), (100, 99, 99.5): ("SELL", 0), (100, 101, 101): ("NOTHING", 0)}.items():
        c.iloc[-3:, 0] = last3
        plan = dip_plan(c, v, days[-2])
        assert (plan["fund"], plan["parts"]) == act, last3
    c.iloc[-3:, 0] = (100, 101, 99)
    low = c.copy()
    low.loc[days[-2]:, "UP"] *= 0.8
    low.iloc[-3:, 0] = (100, 101, 99)
    plan = dip_plan(low, v, days[-2])
    assert (plan["fund"], plan["parts"], plan["hold"], plan["buy"]) == ("BUY", 4, ["UP"], []), plan  # a stock is still held: the fund takes all the money that is left
    assert dip_plan(c.assign(TIP=[100.0] * 144 + [99.0]), v, days[-2])["fund"] == "NOTHING"  # rates rise: none
    first = dip_plan(c.iloc[:-2], v.iloc[:-2], days[-2])
    assert (first["buy"], first["extra"], first["sell"], first["hold"]) == (["UP"], False, [], []), first  # BIG did not dip, FLAT never rose, UP2 is traded less
    assert dip_plan(c.iloc[:-2].assign(**{FUND: c["UP"]}), v.iloc[:-2].assign(**{FUND: 9e8}), days[-2])["buy"] == ["UP"]  # the chip fund itself is never bought as a stock
    coin = [x.iloc[:-2].rename(columns={"UP": "COIN"}) for x in (c, v)]
    assert dip_plan(*coin, days[-2])["buy"] == ["UP2"]  # Webull sells no part of a COIN share: the next stock
    assert first["strong"] < 0 < dip_plan(c.iloc[:-5], v.iloc[:-5], days[-6])["strong"]  # the strong ones fell just now; before that they rose more than FLAT
    # the checklist: how many stocks are left after each test, and every yes or no behind the night's orders
    assert [*first["why"]["funnel"].values()] == [4, 4, 3, 3, 2, 2] and all(first["why"]["stock"].values()) and (first["why"]["passed"], first["why"]["near"]) == (["UP", "UP2"], {}), first
    assert [*first["why"]["fund"].values()] == [False, True, True, True], first  # QQQ did not fall
    assert all(plan["why"]["fund"].values()) and [*plan["why"]["stock"].values()] == [True, False, True] and plan["why"]["held"] == {"UP": (2, False)}, plan  # no money left
    after = dip_plan(c.iloc[:-1], v.iloc[:-1], days[-2])  # both stocks are back over their 5-day average
    assert (after["buy"], after["sell"], after["hold"]) == ([], ["UP"], []), after
    # a US holiday: Yahoo has a row with ^VIX only, and the fall of the day after it must not get lost
    prices = pd.concat({"Close": pd.DataFrame({"QQQ": [100.0, None, 99.0], "UP": [1.0, None, 2.0], "^VIX": [15.0, 16.0, 17.0]})}, axis=1)
    assert [*trading_days(prices)["Close"]["QQQ"]] == [100.0, 99.0]
    # refresh: the list is ordered by money traded, and a new list may not change what is held
    row = lambda t, price, **vol: {"symbol": t, "regularMarketPrice": price, **vol}
    rows = [row("THIN", 10.0, averageDailyVolume3Month=1e6, averageDailyVolume10Day=1e6), row("MID", 50.0, averageDailyVolume3Month=1e6, averageDailyVolume10Day=0), row("NEW", 100.0, averageDailyVolume10Day=2e6)]
    assert biggest(rows) == ["NEW", "MID"]
    pages, answers = {0: [{}] * 250, 250: [{}] * 3}, ["refused", "page", "refused", "page"]
    ask = lambda offset: pages[offset] if answers.pop(0) == "page" else 1 / 0
    assert len(all_pages(ask, (0, 0))) == 253
    full, short = ["BIG", "UP", "UP2", "FLAT"], (c.iloc[:-1], v.iloc[:-1])
    assert same_position(*short, full, ["UP2", "UP", "FLAT"], days[-2])
    assert not same_position(*short, full, ["BIG", "UP2", "FLAT"], days[-2])  # without UP the plan would hold UP2
    c = c.iloc[:-2].drop(columns=["BIG", "UP2"])
    c.loc[days[60]:, "UP"] *= 0.85  # up 36% in 6 months: enough only while the market is not rising
    assert dip_plan(c, v, days[-2])["buy"] == ["UP"]
    c.iloc[-1, 0] = 101
    plan = dip_plan(c, v, days[-2])
    assert plan["buy"] == ["UP"] and plan["extra"]  # not a normal trade any more, but the night has no other order
    assert plan["why"]["near"] == {"UP": [*plan["why"]["funnel"]][-1]}, plan  # it misses the last test only: up 50% in 6 months
    c.loc[days[-4]:, "FLAT"] = 98.0
    assert dip_plan(c, v, days[-2])["buy"] == ["UP"]  # FLAT dipped too and is traded more, but a strong stock comes first
    none = c.assign(UP=[100 + k * 0.1 for k in range(len(c))])
    plan = dip_plan(none, v, days[-2])
    assert plan["buy"] == ["FLAT"] and plan["extra"], plan  # no strong stock fits: any big one that dipped
    assert dip_plan(none.assign(FLAT=c["FLAT"].where(c.index >= days[60])), v, days[-2])["buy"] == []  # on the market for less than 6 months
    c.iloc[-1, 0] = 99
    plan = dip_plan(c, v, days[-2])
    assert (plan["fund"], plan["parts"], plan["buy"]) == ("BUY", 5, []), plan  # the fund took all the money
    c.iloc[-3:, 0] = (98, 98, 99)
    plan = dip_plan(c, v, days[-2])
    assert (plan["fund"], plan["buy"], plan["extra"]) == ("NOTHING", ["UP"], False), plan  # QQQ is below its close of 3 days ago: up 36% is enough for a normal trade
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
    {"dip": lambda: dip(float(sys.argv[2])), "panic": panic, "overnight": overnight, "refresh": refresh, "--test": _self_test}[sys.argv[1]]()
