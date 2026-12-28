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
| 22:00–22:30 | Buy only when price breaks the range **high**: the **first** passing ticker to break (if several break in the same minute, the tightest stop %). One trade a night. Stop = range **low**, set immediately. Chosen 24 Dec 2026: waiting for one pre-picked ticker gave about half the trades (13 vs 25 in 55 days) and less total profit (+30% vs +44%). |
| +1R | Sell everything (1R = entry − stop). Chosen 22 Dec 2026: a 128-rule exit test (16 trades, 1000x bootstrap) put sell-all-at-1R at +1.38%/trade vs +1.30% for sell-half, and it is one order instead of two. |
| 23:30 | Sell everything left. Never hold overnight. |

`backtest.py` still simulates the older sell-half-at-1R exit (within ~0.1%/trade of sell-all).

**Long-run result (28 Dec 2026). It overrides every profit figure below.** On a random sample of 166 nights from January 2016 to 6 October 2026 (Alpaca 1-minute bars, the same rules, first-30-minute volume standing in for rvol, only stocks still listed today) the plan averaged **−0.31%/trade** after Dime fees: 80 trades, 36% wins, 95% range −0.83% to +0.21%, about +0.1% before fees. By period: 2016–19 −0.50%, 2020–23 −0.76%, 2024–Oct 2026 +0.25%. Buying 2 minutes after the alert, as the user does, gave the same (−0.26%). Yahoo 1-hour bars agree: −0.34% on 733 signals before 7 October 2026, +0.31% on 86 since. The +1.5% to +1.9% figures below come from October–December 2026, the best quarter in 2 years and the one the rules were chosen on. None of 26,544 other rule and exit combinations beat luck on the same sample, and earnings gaps did no better than other gaps. So quote about −0.3%/trade as the expected result, don't suggest adding money or a bigger size, and don't call a profitable run of 20 trades proof: a plan with this average still ends 20 trades ahead about 1 time in 3.

Gap ≥4%, RSI ≥55 and dollar volume ≥$20M/day were chosen on 24 Dec 2026 from a whole-market test (4,249 liquid US stocks, Dime fees, one trade a day: the first passer to break):
- 5-minute bars, 55 trading days (7 Oct–23 Dec 2026), the plan exactly: gap ≥3% / RSI ≥50 lost −0.51%/trade (37 trades); gap ≥4% / RSI ≥55 made +0.27% (29 trades, worst drawdown −26%: two cheap, wide-range stocks lost 11–14% each); adding dollar volume ≥$20M made +1.50% (25 trades, 76% wins, worst drawdown −2.3%), positive in every third of the period.
- 1-hour bars, 2 years (a pessimistic 60-minute-range version of the plan; trade-by-trade correlation 0.86 with the 5-minute results where both exist): stocks trading under $20M/day, and companies under $2B, did worse in 7 of 8 quarters. Gap 4% vs 3% and RSI 55 vs 50 made no clear difference.
- 1-minute replay of the last 4 weeks the way the alerts work (buy and sell by hand 1–3 minutes after an alert): about +0.5%/trade better than the 5-minute model (over the 10-year sample the two gave the same result).
- No consistent gain from about 60 other changes: entry (touch, 2 closes, retest, chase limit, later entry, 15/45/60-minute range), stop (mid-range, capped, ATR), exit (other targets, trailing, breakeven, time stops, exit times 10:45–15:55; holding to the close lost money), sizing (splitting money, risk-based) or picking by gap, rvol or range.
- Second round the same day: a 5-day-run cap (`run5_%` ≤ 20%). Signals from stocks already up more than 10/15/20/30% in the 5 days before averaged −0.6/−0.9/−1.1/−1.4% on the 1-hour data vs −0.3% for all; the cap was better in 7 of 8 quarters and lifted the 5-minute result from +1.50% to +1.64%/trade with the same 25 trades. Not adopted: holding overnight (selling at the next open was worse in 5 of 8 quarters, at the next close in 6; on the 24 trades of the final rules +25% vs +57%, worst trade −8.6%), sitting out when SPY is below its 20/50-day average (no difference), a second trade the same night (trades almost never close before 10:30: 0 stops, 3 targets, 51 time exits out of 54), ranking passers instead of buying the first to break (always fewer trades and less total profit), the same breakout on index ETFs (lost money), pausing after losing streaks (losses don't cluster).
- Third round (same day), 55-day totals against +57% (24 trades) for the final rules with the live scanner's top-50 coverage. Not adopted: small fixed targets (+1%: +10%, +2%: +32%; the profit comes from holding to 11:30, so don't sell early); a buy-stop order at H instead of waiting for a close above it (+43%, worst trade −6.9%); waiting past the first 5 minutes (+40%) or skipping stocks that break in them (+20%); looser or very-high-rvol fallbacks on nights with no passer (1–4 trades each, losing on average; day-2 stocks never came up); setups inside 11:00–12:30 NY for a summer 22:00–23:30 Thai window (0% to +15%: in summer trade 21:00–22:30 Thai instead); wider scanner coverage (+42% to +49%); opening range ≥ 1× ATR (18 trades, +45%); gap above yesterday's high (23 trades, +57%, no gain); rvol ≥ 1.5 (the same trades). Buying 0.5% / 1% above the trigger cuts +57% to +36% / +21%, so speed matters.
- Honest estimate: the final rules' +1.93%/trade is measured on the days they were chosen on. Choosing the best of 216 rule sets without seeing the test month still picked gap ≥4% and ≥$20M/day every time and made +1.44%/trade on the unseen months (27 trades, 78% wins).
- Half-day sessions are quiet: the 5 since December 2024 had 5 passers in total and one breakout (−0.75%, 1-hour data).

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
| `avg_vol` × `price` | ≥ $20M/day | Thinly traded, cheap names had wide ranges and lost 11–14% in one trade; they did worse in 7 of 8 quarters |
| `above_vwap` | price > today's VWAP | Buyers in control intraday |
| EMA | price > EMA20 **and** > EMA50 | Trading with the daily trend. The `trend` column (UP = price > EMA20 > EMA50, MIX, DOWN) is info only: MIX can still pass |
| `rsi` | 55–80 | Strong but not exhausted |
| `run5_%` | ≤ 20% | Rise over the 5 trading days before today; stocks that already ran did worse, more so the bigger the run |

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

## Two other plans (`night.py`, 29 Dec 2026)

The user's rule for real money (29 Dec 2026): only a plan whose wins add up to more than its losses after fees.

| Plan | Tested | Won per 1 lost, after fees | Real money? |
|---|---|---|---|
| Panic night, Dime (rule widened 29 Dec 2026) | 115 trades Feb 2024–28 Dec 2026 as one small account; 10 years with opening prices only | 1.91; 1.97 over 10 years | Yes, 3–4 trades a month |
| Overnight, commission-free account | every night for 2 years | 1.16–1.25, but 0.38 in the last 57 nights | Only while its 60-night score is above 0 |
| Overnight, Webull 0.10% / Dime | same | 1.02–1.05 / 0.93–0.96 | No |
| Breakout plan above, Dime | 10-year sample, 87 trades | 0.75 (−0.26% a trade) | No; the 8 live trades of December 2026 won in an unusually good quarter |

- **Panic night** (`python night.py panic`, start by 9:20 New York). Counts the stocks trading ≥$50M/day (price ≥$5) that are down 10%+ over 5 days and open 2%+ lower.
  - `PANIC NIGHT`, at least 2% of them: buy with equal money the 3 deepest opening gaps among those trading ≥$150M/day, price ≥$6.67, down 3%+ yesterday, opening 3%+ lower, ATR(14) ≤11%.
  - `DROP NIGHT`, 0.3–2% and the Nasdaq (QQQ) opens lower: buy 1 stock, the widest ATR(14) (≤11%) among those trading ≥$150M/day, price ≥$6.67, down 5%+ over 5 days, opening 1%+ lower and 1–6 points further down than the average of the 15 stocks it moves most like. A stock 6+ points below its group has bad news of its own and tended to keep falling.
  - Buy by 9:45 New York; at 10:00 the edge is gone. Look twice a night, at 9:31 and 11:28 (`python night.py sell NIGHT TICKER=PAID`): sell a stock once it is 1%+ above the buying price, and whatever is left at 11:28 on the 3rd night after the buy. No new buy while anything is still held. No stop: selling at −8% or −12% cut the average.
  - Tested after Dime's fees (Feb 2024–28 Dec 2026, one account, whole market): 115 trades, 77% won, +1.27% a trade (average win +3.5%, average loss −6.0%, worst −19%), deepest fall of the account −27%, 23 of 35 months up. PANIC NIGHT +2.6% (23 trades), DROP NIGHT +0.9% (92 trades, not significant by itself in this window: t 1.7). With only the stocks in `liquid_stocks.txt`: +0.99%, 1.59 won per 1 lost, fall −35%.
  - Ten years with opening prices only (sell at the first open in profit, 3rd night at the latest): about 31 trades a year, +1.8% a trade, 75% won, deepest fall −52%, 2022 lost 16%. If the true edge is half of what was measured, 30 trades end in profit 71% of the time; if there is none, 45%.
  - The rule was picked from about 22,000 variants. All of them made money in 2021–26 on nights with 0.3%+ falling, and picking each year's rule from earlier years only still made +1.4 to +1.7% a trade in 2019–26, so it is not one lucky variant. Companies that vanished were included for 2022–mid-2025 only (−0.05% a trade).
  - `night.py` replayed on past nights: same stocks as the test on 36 of 39 panic nights and 100 of 111 drop nights.
- **Overnight** (`python night.py overnight`, start by 11:20 New York). Among stocks trading ≥$300M/day at ≥$6.67, buy the 3 that have risen most from today's open at 11:30 New York and sell them at the next open. +0.37% a night before fees over 2 years, −0.8% over the last 60 nights. The script prints that 60-night average as SCORE; nights with it above 0 made +0.50%, the others −0.43%. Over 10 years (bought at the close) the others still made +0.25%, so the score is a brake, not a forecast.
- `night.py` replayed on past nights gives the tested overnight picks: 2,145 of 2,181 (2 years).
- The same money can only be in one plan: after buying on a panic night, take no breakout trade until everything is sold.
- **Trading every night does not work.** 99 factors together (own moves, gap, volume, sector group, index and VIX moves, rates, dollar, oil, gold, bitcoin, Asian markets, calendar) in a model trained on earlier years only, one stock forced every night of 2018–26: −0.06% a night sold at the next open, +0.14–0.18% sold at the first open in profit. What mattered, strongest first: opening gap minus the group's gap, the group's gap, a lower index open, a big 5-day fall, a high 1-year return (overnight). Volume, price level and nearness to the 1-year high did not. Analyst ratings and upcoming earnings dates were not tested.
- Also rejected on 29 Dec 2026: loosening 0.3% to 0.1% to trade more often (1.5× the trades, the same total profit, a deeper fall); the mirror image on nights when many stocks soar (−2x Nasdaq fund, or the group's laggard: −0.4 to −0.6% a trade; the group's leader: 0.0%). Around the US jobs report the plan was weaker (43 nights in 10 years, −0.7%), but not in 2024–26 with evening checks (16 nights, +1.0%), so it is only a warning line in the email.
- News without a login: this week's calendar `https://nfs.faireconomy.media/ff_calendar_thisweek.json` (Forex Factory, New York time) and the last 100 headlines `https://www.financialjuice.com/feed.ashx?xy=rss`. Neither has an archive, so headlines could not be tested: use them to explain a night, not to pick or drop a stock.

## Sizing and fees

- Risk per trade ≤ 1–2% of the account: shares = (account × 1%) ÷ (entry − stop).
- Dime: $0.01/share applies only under $6.67; at $6.67+ it is 0.15% per side. No minimum commission (per reviews; tell the user to confirm in the app);
  first US trade each month free. Keep money in USD between trades to avoid FX each time.
- Show results in R and in both USD and THB (fetch `THB=X` from Yahoo for the rate).
- The long-run test shows no edge after fees: keep the current small size or paper trade, and don't suggest top-ups.

## Answering "what if I had bought X"

Fetch that day's 5-min bars, replay the rules with `backtest.trade(day)` for R, convert to money
(entry at range high, everything at +1R if hit, otherwise at the close of the bar ending 2 h after the open —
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
