---
name: momentum-trading
description: Momentum (หุ้นซิ่ง) day-trading workflow for this repo's scanner — running the scan at the right time, reading every criterion, opening-range-breakout entry/stop/target/exit in Thai time, position sizing, Dime fees, price-alert emails and backtesting. Use it whenever the user asks to scan stocks, whether a ticker is worth buying, when to buy or sell, where to put a stop, how much to invest, what a column in the scan output means, how a past night would have turned out, or wants to tune or backtest the criteria — even if they just paste a ticker like "SMX" or ask "ตอนนี้ควรลงไหม".
---

# Momentum day trading with this scanner

The user trades US small/mid caps from Thailand through the Dime! app, usually from a phone, in Thai.
Answer in Thai, short, with tables. Every answer that touches buying or selling ends with
"ไม่ใช่คำแนะนำการลงทุน", because this is a personal tool, not advice.

## The system in one table (Thai time)

US market opens 21:30 in winter (Nov–Mar) and 20:30 in summer. Times below are winter; subtract 1 hour in summer.

| Time | Step |
|---|---|
| 21:30–22:00 | Opening range forms. Do nothing. |
| 22:01 | Scan (`python momentum_scanner.py`). Note each passing ticker's 30-min range high/low. |
| 22:00–22:30 | Buy only when price breaks the range **high**. Stop = range **low**, set immediately. |
| +1R | Sell everything (1R = entry − stop). Chosen 22 Dec 2026: a 128-rule exit test (16 trades, 1000x bootstrap) put sell-all-at-1R at +1.38%/trade vs +1.30% for sell-half, and it is one order instead of two. |
| 23:30 | Sell everything left. Never hold overnight. |

`backtest.py` still simulates the older sell-half-at-1R exit (within ~0.1%/trade of sell-all).

Gap ≥4% and RSI ≥55 were chosen on 24 Dec 2026 from a whole-market test: ~2,000 liquid US stocks, 54 trading days (7 Oct–23 Dec 2026, Yahoo 5-minute bars), about 60 one-change variants plus combinations, buying the first passer to break with Dime fees. Old rules +0.42%/trade (33 trades, 55% wins, worst drawdown −11%); new rules +1.35%/trade (25 trades, 72% wins, −3.9%), better in both halves of the period. The same test found no gain from a tighter stop, a 15- or 60-minute range, a later entry, a bigger target or holding past 11:30 New York time (holding to the close lost money). 54 days is short: re-check after 20 live trades.

Why this exact shape: `backtest.py` tests these rules (30-min range, entry only in the next 30 min,
exit 2 h after open). Advice that departs from it — later entries, holding overnight, dip buying —
is untested, so say so instead of improvising.

## Scan criteria (`momentum_scanner.py`)

A ticker passes only if all hold:

| Column | Rule | Why it matters |
|---|---|---|
| `gap_%` | ≥ 4% | Fresh demand at the open; a gap down is not momentum |
| `rvol` | ≥ 2× | Volume vs the *same time of day* on past days (5-min bars), so it works 30 min in |
| `avg_vol` | ≥ 1M | Enough liquidity to get in and out |
| `price` | ≥ $2 | Dime charges $0.01/share under $6.67 — ~1% round trip at $2, 7%+ on pennies |
| `above_vwap` | price > today's VWAP | Buyers in control intraday |
| EMA | price > EMA20 **and** > EMA50 | Trading with the daily trend. The `trend` column (UP = price > EMA20 > EMA50, MIX, DOWN) is info only: MIX can still pass |
| `rsi` | 55–80 | Strong but not exhausted |

Info only (not filters): `hi52_%` (distance from the split-adjusted 52-week high; near 0 = no overhead
sellers; −90% or worse usually means serial reverse splits and dilution — call that out as a red flag),
and for each passing ticker the float, short interest and last-48h headlines.
A gap with a real catalyst (earnings, upgrade, contract) holds better than one without; a small float moves harder.

If the user's stated fill doesn't match the data (e.g. a "breakout" buy price the 5-min bars never
reached), say so and ask them to check the fill in Dime before relying on the numbers.

When the user asks about a ticker that did not pass, run `python momentum_scanner.py TICKER`,
show which rows fail and why in plain Thai, and don't suggest buying it anyway — not even an
"if you still want in" recipe, since any entry outside the plan is untested. Users tend to chase
whatever is moving in their app; gently point out the scanner already covered ~200 names.

## Sizing and fees

- Risk per trade ≤ 1–2% of the account: shares = (account × 1%) ÷ (entry − stop).
- Dime: $0.01/share applies only under $6.67; at $6.67+ it is 0.15% per side. No minimum commission (per reviews; tell the user to confirm in the app);
  first US trade each month free. Keep money in USD between trades to avoid FX each time.
- Show results in R and in both USD and THB (fetch `THB=X` from Yahoo for the rate).
- While the edge is unproven (backtest has only a handful of trades), push small size or paper trading.

## Answering "what if I had bought X"

Fetch that day's 5-min bars, replay the rules with `backtest.trade(day)` for R, convert to money
(entry at range high, half at +1R if hit, rest at the close of the bar ending 2 h after the open —
23:30 Thai time in winter). Group bars into days in New York time (as Yahoo returns them): converting to
Bangkok time first splits each US session at midnight and silently breaks `intraday_rvol`. Convert to
Thai time only for display. State fees/slippage are excluded.

## Price alerts

Phone push does not reach the user from a cloud session; email does (Gmail connector, to the user's own
address). For an open position run `python watch.py TICKER TARGET STOP` in the background (deadline defaults to 11:28 New York time, so daylight saving is handled; an explicit HH:MM is Thai time). For breakout alerts run `python watch_break.py TICKER=H ...` (deadline 10:30 New York time); it prints a BREAK line for every ticker that broke in the same poll, and a NEAR line (heads-up) for one whose close is within 0.3% below H; restart it for the rest, writing TICKER=H! for a ticker that already got its NEAR heads-up; when it
exits, email the result with the action in the subject ("NWL hit 7.22 — sell all"). Suggest Dime's own
stop/limit orders too, since Yahoo data can lag ~15 min.

## Backtest

`python backtest.py` (≈25 s, last ~60 days of 5-min data, watchlist only). To compare criteria, patch
thresholds in a scratch script rather than editing the repo, and only change defaults when a variant wins
on a meaningful number of trades — a handful of trades is noise, say so.
