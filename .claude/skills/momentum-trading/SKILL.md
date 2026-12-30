---
name: momentum-trading
description: Momentum (หุ้นซิ่ง) day-trading workflow for this repo's scanner — the nightly plan in use (`orders.py` and `night.py dip`: what to buy, hold and sell at 21:35 Thai), running the scan at the right time, reading every criterion, opening-range-breakout entry/stop/target/exit in Thai time, position sizing, Dime fees, price-alert emails and backtesting. Use it whenever the user asks to scan stocks, whether a ticker is worth buying, when to buy or sell, where to put a stop, how much to invest, what a column in the scan output means, how a past night would have turned out, or wants to tune or backtest the criteria — even if they just paste a ticker like "SMX" or ask "ตอนนี้ควรลงไหม".
---

# Momentum day trading with this scanner

The user trades US stocks from Thailand, usually from a phone, in Thai: in the Webull Thailand app since 29 Dec 2026, in Dime! before that (see "Webull" below).
Answer in Thai, short, with tables. Every answer that touches buying or selling ends with
"ไม่ใช่คำแนะนำการลงทุน", because this is a personal tool, not advice.

## The plan in use (since 29 Dec 2026, changed on 30 Dec 2026)

One email a night at 08:41 New York (20:41 Thai in winter), laid out as in `email.html` beside this file. `python orders.py go` reads the Webull account, makes the plan, waits until 21:35 Thai (20:35 in summer) and sends it: the sales first, then the chip fund, then the stock. The email is written from what that run prints. `python night.py dip CASH USD=SHARES NVDA=SHARES@DAY-BOUGHT` prints the same plan without the account, for a night on which the program cannot run. No scan, no breakout emails, no watchers. Only closing prices decide, so the evening before the open is early enough; a run before 12:00 Thai still shows the day before.

| Part | Buy | Sell | Money |
|---|---|---|---|
| **USD** (ProShares Ultra Semiconductors, 2x chip fund, not dollars; SOXL until 29 Dec 2026) | every night after QQQ closed down | the night after QQQ closed up: all of it, or down to half of the pot while chips rise (next row) | **all the money that is free** (the user's decision of 29 Dec 2026); nothing if interest rates after inflation were rising when the run of falls began (TIP fund lower than 60 trading days before). Stocks that are held are not sold for it |
| **USD, the half that stays** (since 30 Dec 2026) while chips rise: SMH above its 200-day average, and rates after inflation not rising | on a night without an all-in buy, when the fund is more than 8% of the pot under its half | on a night without an all-in buy: all of it once one of the two is no longer true, else what is more than 8% of the pot over half | half of the pot |
| **Strong stock after a dip**, only when the strong stocks (up 30%+ in 6 months, among the 200 most traded) did worse than all 200 over the last 5 days | the most traded stock (≥$500M a day, ≥$6.67) with RSI(2) under 15 and a close not above its 5-day average, up 30%+ in 6 months (50%+ when QQQ is above its close of 3 days before); 1 new a night, as long as money is free | the night after it closes above its 5-day average, or after 10 nights | 20% of the pot |
| **Extra trade**, only on a night with no other order | the most traded stock with RSI(2) under 50 and a close not above its 5-day average, whatever the strong group did: one that is up 30%+ first, else any big one (≥$500M a day, ≥$6.67, 6 months on the market) | the same | 7% of the pot (20% until 30 Dec 2026) |

An order under 5% of the pot or under $1 is not sent. **Nothing is remembered from other nights:** the plan looks at what is really held, so an order that failed is planned again the next evening, and money that was paid in is used by the next order. The first version replayed every night since 29 Dec 2026 and would have forgotten a sale that failed.

The CHECK lines under the orders are the checklist of the night: every yes or no behind the chip fund, the half that stays and the dipped stock, how many of the 700 stocks are left after each test, the big ones that miss a single test, how long each stock has been held, and whether the two price sources agree. They come from the same conditions that place the orders.

Prices: Yahoo, checked every evening against Alpaca's daily bars. The second source takes over when Yahoo is down, a day late or incomplete. When the two disagree by more than 0.5 points about the last move of QQQ, SMH, TIP or USD, nothing is sent. Over 2,763 days they never differed by more than 0.44 points, and both gave the same orders in 180 of 180 comparisons. On some US holidays Yahoo has a row in which only ^VIX has a price; `trading_days` drops it.

Test of the live program (30 Dec 2026): `dip_plan` itself on 2,560 nights from 20 Oct 2016 to 28 Dec 2026, from what a pretend account held each evening, whole market with vanished companies, real 21:35 prices for the fund and 9 of 10 stock orders, Webull's fee, 0.09% (USD) and 0.02% (stocks) lost on each side.

| | Sales | Average | Won | Won per 1 lost, by money | 1 in 10 loses at least | Worst |
|---|---|---|---|---|---|---|
| All | 1,510 | +1.13% (t 6.5) | 64% | 1.93 | 5.8% | −48% |
| USD | 436 | +2.69% (t 8.8) | 70% | 2.51 | 4.1% | −22% |
| Strong stocks after a dip | 395 | +1.16% (t 2.9) | 61% | 1.44 | 7.6% | −40% |
| Extra trades | 679 | +0.12% (t 0.5) | 62% | 1.01 | 5.9% | −48% |

- The whole pot: +75% a year (+55% in 2016–21, +99% in 2022–26), deepest fall −37% (February to March 2020), 18 months below an old peak, only 2022 lost (−25%), 2018 +2%, worst month −25%. Nights up 56%, worst −16%, 6 nights of −10% or worse in ten years. An order on 4.5 nights a week; 85% of the weeks have 4 or more, 66% all of them. No plan wins every night: say so. The research simulator, which proposed the change, gave +69%, −37%, 1.84: quote +69%, the difference is chance.
- Expect half of it. In 2007–2016 (opening prices, vanished companies missing) the plan before the change made only +10% a year, −45%, and lost in 2010, 2011 and 2012; the fund part made +15% a year with the half that stays, +8% without it. In a crash like 2000–02 about 90% of what is in the fund is lost.
- 85% of the growth comes from USD, 15% from the strong stocks, none from the extra trades. The user wants an order almost every night and wins above losses (29 Dec 2026: "จะลงทุกวันให้ได้"), which is the only reason for the extra trade: it breaks even at best, and costs nothing at 7% of the pot. Without it +76% a year, but 2.7 nights a week.
- **Offered on 29 Dec 2026, the user kept the plan as it is ("แผนเดิม"), so do not offer it again unasked:** no extra trades while QQQ is below its 200-day average. +53% a year, deepest fall −32%, 2022 −16% instead of −32%; 2007–2016 unchanged (+10%, −45%). Averages of 50, 100, 150 and 250 days and "10% below the 1-year high" gave about the same. The price: 4.0 nights a week on average, 77% of the weeks with 4 or more, and 1.5 nights a week in a year like 2022.
- **Why half of the pot stays in USD while chips rise** (proposed and adopted on 30 Dec 2026). Against the plan of the day before, both in the research simulator: +69% a year against +52%, deepest fall −37% against −45%, 1.84 won per 1 lost against 1.48, 18 months instead of 31 for a new high, worst month −27% against −24%. Half and extra trades of 20%: +65%, −46%.
  - All 175 neighbours (30–100% kept, averages of 50–250 days, extra trades of 0–20%) earned more than the old plan, and it does not matter whether SMH, USD or QQQ says that it is an uptrend. The same idea on 20 other funds at 2x beat "dips only" in 19, 20, 19 and 19 of them (1999–2007, 2007–16, 2016–21, 2022–26). Chosen every New Year from the years before only, it made +79% a year against +60% in 2019–26. The fund part alone since 2007: +40% a year against +30%, deepest fall −49% against −48%.
  - Doubts: about 800 ways were tried that day; the chance that the gain is luck is 4% by itself, more after so many tries. Part of the gain is simply more time in a chip fund in ten good years for chips.
  - From $31 with 1,000 THB more a month, started in any month since Oct 2016, the middle result after 5 years (60,007 THB paid in) was 266,656 THB against 156,817 for the old plan; after 1 year (12,008 paid in) 15,991 against 15,782.
  - Chips were rising in this sense on 57% of the nights since Oct 2016, in 77 stretches of 19 nights on average. One such night in USD made +0.4% on average (57% up, 1 in 10 lost 4.1% or more, worst −24%). On 29 Dec 2026 SMH was 16% under its 200-day average: the half that stays begins when chips are back above it.
- The plan until 30 Dec 2026 (5 parts, all of USD sold after an up close, extra trades of 20%), measured the same way: +49% a year, −44% (July 2021 to November 2022), 1.63 won per 1 lost, 2022 −32%.
- 5 to 10% of the orders failing at random hardly changes the result (+74% and +73% a year against +74%), 20% leaves +63%.
- No clear gain (measured in 2016–21 and 2022–26, most of them in 2007–16 too): volume that was high for 6 months too (against stocks with one burst, such as KODK), not up more than 150% in 6 months, a daily move of 7% or less, no extra trades with VIX at 25 or more, no USD on calm nights after a fall under 0.25% or 0.5%, selling the stocks first so that the whole pot goes into USD.
- A few minutes do not matter: USD alone made +1.18 to +1.35% a round at 21:30, 21:35, 21:40, 21:45 and 21:50. If 0.2% were lost on each side, the whole plan would make +27% a year.
- Later in the night is worse, also for a program that needs no sleep (30 Dec 2026, ten years, fees included): USD bought and sold at the same half hour made +1.26% a round at 9:30 New York, +1.11% at 10:00, +1.04% at 10:30, +0.96% at 11:00, +0.76% at 12:00, +0.66% at 14:00 and +0.40% at the close; no mix of two hours beat 9:30. The whole plan at the close: +21% a year, deepest −58%, 1.34 won per 1 lost, against +49%, −44%, 1.63.

**Measured with SOXL in the place of USD, before the change.** What it says about the rules still holds, its yearly figures do not. The same test with SOXL: +83% a year, −44%, 1.80 (the first version of the test said +80%, −44%, 1.71).

- **Size of the SOXL order** (measured with only strong stocks as extra trades; a year, deepest fall; in brackets the SOXL part alone in 2004–2016, three times the chip index until 2010): 2 parts, 3 when VIX is 20 or more (planned until 29 Dec 2026) +52%, −35% (+5%, −44%); 2 parts, everything when VIX is 20 or more +64%, −34% (+8%, −52%); everything every time +81%, −44% (+2%, −77%). The middle one was advised, because rounds with VIX under 20 lost 0.17% each in 2004–2016; the user saw this and chose everything every time ("ลงหมดทุกคืนที่ซื้อ SOXL"). Selling the stocks first, so that the whole pot goes in: +97%, −48%, not adopted (68% of the weeks with 4 nights). Stocks with the whole pot too: +33%, −83%.
- **An order on all 5 nights is not better** (asked and tested on 29 Dec 2026): 864 ways to fill the idle nights, on 2016–26 and on 2004–16 (rougher: opening prices, three times the chip index before 2010, vanished companies missing). The plan of that day, with only strong stocks as extra trades, made +81% and +12% a year (deepest −44%, −66%) with orders on 4.0 nights a week and 4 or more in 72% of the weeks. 258 of the ways gave an order on every night in 95% or more of the weeks: the middle one made +71% and +2%; the best of 2016–26 +86% and −50% there, but −2% a year and −78% before; none beat the plan in both periods.
  - The two periods disagree about most changes (correlation −0.46), so never choose by 2016–26 alone: QQQ for one night instead of the extra stock trades made +89% there but +1% before; no extra trades at all +99% but +7%.
  - More nights at almost no cost, **adopted the same day**: when no strong stock fits, the extra trade takes any big stock that dipped (mostly AAPL, TSLA, AMZN, META). It costs 1–2 points a year in both periods, less than chance alone moves them; the added trades made +0.36% and −0.10%. With one limit of 2 for both kinds +84% and +10%, but 4.3 nights; without looking for a strong stock first +72% and +8%.
  - SOXL in two steps (4 parts, the last one on the second night of a fall) made the same as all at once: +81%, −41% and +13%, −65%, 4.1 nights.
- Measured with Dime's fee and SOXL at 2 / 3 parts, +44%, −35%, 1.56 (a year, deepest fall, won per 1 lost): the first version with an eighth or a sixteenth of the pot per stock +26%, −33%, 1.41 (its stock part lost money); SOXL 1 / 2 parts +29%, −31%, 1.47; 2 / 5 parts +55%, −35%, 1.66; 3 / 5 parts +64%, −40%, 1.67; also 1 part while rates rise +41%, −49%, 1.45; stocks bought whatever the strong group did +33%, −50%, 1.39; 4 parts +44%, −50%, 1.48. A bigger pot pays a smaller share in fees: 62 USD +47%, 100 USD +49%, 300 USD +51% a year. Time of the orders (a year): at the opening price +37%, 21:35 +44%, SOXL at 21:40 +43%, 21:45 +42%, 22:00 +39%, 22:30 +35%; for the stocks the minute makes no difference (within 0.05% from 21:30 to 23:00). So never before the open, and SOXL by 21:45.
- The next three points were measured with a flat 0.35% a round trip. Not the market in disguise: on the same nights a random strong stock below its 5-day average made −0.02% against the normal dips (0 of 120 random sets as good) and +0.32% against the extra trades (3 of 40 as good). Bought one night late the normal dips still made +0.31%.
- Other years: the stock rule made +0.77% a trade in 2000–2016 (1,110 trades, 1.52 won per 1 lost) and the extra trade +0.22% (1.17); Yahoo prices, so vanished companies are missing. SOXL with the same money every time did not work before 2016 (three times the chip index: −0.84% a round in 2000–02, −0.37% in 2003–07, +0.44% in 2008–09, −0.02% in 2010–15); with the interest rate and VIX rules it made +0.3% in 2004–2016 (1.13 won per 1 lost). The size rules were picked with those years in view, so the future will be weaker than the table.
- SOXL by the size of QQQ's first fall, VIX under 20: under 0.5% +0.79% a round (59% won, 1 in 10 lost 5.8% or more), 0.5% or more +1.66% (69%, 1 in 10 lost 7.7% or more); with VIX 20 or more 1 in 10 lost 4.1% or more. Leaving the small falls out made less in total. Bought on the second night of a fall it still made +2.06% (165 rounds), so a missed first night can be made up.
- Do not sell early or set a stop: selling the next night −0.06% a stock trade, a stop at −8% or −12% leaves +0.1%, at −20% +0.3%; targets of 3.5–5% on SOXL remove over half of its profit.
- Stock list (`liquid_stocks.txt`): `python night.py refresh` rewrites it from Yahoo's screener, about half a minute; a scheduled task runs it at 13:17 Thai on the 28th of March, June, September and December. It prints KEPT instead of writing when more than 50 of the 700 biggest companies would be gone (Yahoo's answer is incomplete then; try again the next day). A stock that leaves the list while it is held still gets its prices and is sold by the same rules.

**Factors** (on 29 Dec 2026 the user sent lists numbered up to 2,000 and wants all of them considered; many are one thing under several names, and most of the rest are company figures that change once a quarter, while a trade here lasts 1–10 nights). About 500 daily measures known the evening before, among them 380 market-wide ones, were split against the plan's own trades and against 2000–2016:
- **The strong group's own fall helps, adopted.** Dips bought after the strong stocks did worse than all big stocks over 5 days made +0.77 / +1.48% (2000–07, 2008–16) against +0.56 / +0.10%; since 2016 +1.09% against −0.02%. All 45 settings tried in 2000–2016 and all 21 since 2016 (100–400 stocks, 2–10 days, −1 to +1%) won as much or more per 1 lost than the same size every time.
- **Interest rates help, adopted.** SOXL rounds while the TIP fund was lower than 60 days ago: −1.24 / −0.02 / −0.16 / −0.35% (2004–10, 2010–16, 2016–21, 2022–26); otherwise +0.19 / +0.26 / +1.60 / +1.97%. All 19 settings tried (40–120 days, −1.5 to 0%, plain 10-year bonds) cut the deepest fall from −53% to between −22% and −32% at the same yearly profit.
- **Fear helps.** SOXL after a VIX close of 20 or more was better than under 20 in all four eras. It set the size until 29 Dec 2026; now it only says how strong a round is. Dips pay more after the market has fallen for 3 days, hence the stricter 50% rule on other nights.
- Same thing under other names: VIX against 3-month VIX, QQQ's RSI, MACD, EMA9–50 and distance from its high, new highs minus lows, junk bonds, oil. Also McClellan and advance-decline lines, share of volume in rising stocks, TRIN, the day part of QQQ's last days, value against growth, luxuries against necessities, market volatility, an own copy of the Fear & Greed index. None was better than the 3-day rule in both eras. The 10-year yield, long against short bonds and regional banks say the same as the TIP rule.
- Deeper dips pay more in both eras (further under EMA9, lower MACD, gap down, further below the 1-year high). Requiring one normal day's move under EMA9 gave +0.66% instead of +0.52% a trade but a quarter fewer trades and the same yearly profit; choosing by these among the 5 most traded was not better in both eras.
- QQQ closing in the lowest fifth of its day: SOXL rounds +2.92% against +0.05% in 2016–21, but no difference in 2010–16 and 2022–26, so doubling the money then is only a bigger bet. Not adopted.
- Leaving out the calmest stocks (daily range under 2–4%): same or less profit. Close inside the day's range, illiquidity, beta, strength without the market, jumps, skew, smooth trend, overnight part, volume trend, time since listing, money flow index, place inside the Bollinger bands, distance from the 20- and 126-day VWAP, estimated spread, gaps filled the same day: no rule that held in both eras. Wide Bollinger bands are the wide daily range again.
- 23 kinds of nights (inflation, jobs, PMI, consumer confidence, Fed decision, minutes and dot plot, options expiry, index rebalancing, month end, earnings season, QE/QT, election, tariff months): 3 of 46 splits clear, about what luck gives. Dips bought the night before inflation (+2.55%, 46 trades) or the Fed (+3.29%, 38) are the ones to re-check with more data.
- No steady effect: dollar, euro, pound, yen, yuan, franc, baht, bitcoin, gold, silver, copper, aluminium, natural gas, uranium, lithium, wheat, coffee, shipping, housing, REITs, mortgage, corporate and emerging bonds, loans, private credit, yield curve, Fed funds futures, volatility premium, stock-bond correlation, top-50 concentration, quality, size and low-volatility funds, software, cyber security, insurance, banks, refining margin, oil and gas curves, corn, soybeans, sugar, cotton, cattle, platinum, palladium, rare earths, nuclear, airlines, hotels, retail, cars, data centres, memory chips, private equity, merger funds, new listings, curve butterfly, bond-yield volatility, breadth against its average, SMA200, support, industry (chips +0.60% then +1.19%, energy +0.91% then −0.05%), Taiwan, Korea, Japan, China, Europe and India, today's Asian closes, own news or volume jumps, weekday, summer time.
- Property, building, utility and telecom groups (23 funds and leading companies, lists 1,801–2,000): 7 of 132 splits of the plan's trades clear, luck gives about 5. Dips after power producers fell pay more: the strong group's own fall again.
- Baht: the pot is in dollars. USD/THB typically moves 4.7% in a year (−23% to +22% since 2004).
- **Short selling** (FINRA's daily files, August 2018 on): among all strong stocks below their 5-day average, those whose share of volume sold short was above their own 20-day average made 0.52% a trade less than the others of the same night (t −4.5; −0.70% in 2018–21, −0.42% in 2022–26). On the plan's own trades the gain is small and unsure: 19 settings of a filter gave +46 to +52% a year against +46%. Not adopted while the pot is small: about 4 THB a month, against dozens of downloads a night and a replay that changes when a file is missing. Look at it again when the pot is above about $300.
- Put/call ratio (Cboe, the free files end in October 2019): high is fear again (dips +0.70% against 0.00% in 2006–16), nothing steady in 2016–19.
- Not testable with the data at hand: earnings dates (Nasdaq's site does not answer automated requests), insider trades (the SEC wants contact details in every request, so none were sent), actual against forecast numbers, EPS and guidance, short interest, fund flows, futures positions, 13F holdings, dealer gamma, order book, dark pools, social media mentions, prediction markets.

## Webull (since 29 Dec 2026)

- The whole pot moved from Dime on 29 Dec 2026, by way of baht, for 0.3% (a dollar transfer would have cost about 650 THB). Top-ups go to Webull too, and must be exchanged to USD in the app.
- With the Webull connector Claude reads balance, positions and fills, and prepares each order with `place_stock_instruction` (LIMIT only, whole or fractional shares, one order a call). It becomes an order only when the user confirms it in the Webull app: 21:35–21:45 Thai. Prepare only the plan's orders, each once. Fractions of a share: from $1, up to 5 decimals. Never write the account number into this repo.
- Fee: 0.10% without a minimum, + 7% VAT, on a sale also the SEC fee (at least $0.01). An order with all the money must fit the cash at its limit price plus the fee: shares = cash / (1.0011 x limit). With the limit 3% above the price 98–100% of 399 SOXL rounds were filled that night and about 3% of the cash stayed over; 1% missed up to 10% of them, 5% left 5% over.
- **`orders.py` sends the plan without a confirmation** (written 30 Dec 2026). The user agreed to its limits the same day (real money, no trial), entered the key and approved the login at 11:16 Thai; the program then read the same cash and shares as the connector. Whenever it cannot run, every order is an instruction they confirm. **No real order has been sent yet**; the first one can come on 31 Dec 2026.
  - `python orders.py` only looks: account, plan, checklist, what was sent tonight. `python orders.py go` prints the same, waits until 9:35 New York and sends. `--without NVDA` after either leaves a stock out tonight. `python orders.py login` only asks for the login.
  - `go` tries an order 3 times in the first minutes and then once every 5 minutes until 10:30 New York (22:30 Thai). It asks Webull about its own orders before each one, by fixed numbers (`20261230-BUY-USD-1`), so it can be started again at any time without buying twice. Two runs at once: the second one stops ("another run is at work"). Never both ways, `go` and instructions, for one order.
  - **The machine may be stopped while the chat is quiet** (on 30 Dec 2026 it was started anew after less than 5 quiet minutes), and then a waiting program is gone. A command that runs in the background seems to keep it alive: a test of the same day wrote the time every 10 seconds through 48 quiet minutes without a gap. The nightly task starts the program at 20:41 and, to be safe, again at 21:31.
  - What it prints: BOUGHT and SOLD are fills; AGAIN IN 5 MINUTES gives the reason and goes on by itself; NOT DONE is final for tonight, the next evening plans it again; NOTHING SENT gives the reason; NOT IN THE PLAN is a stock that somebody else bought (it touches only the fund and the stocks of its own orders of the last 45 days).
  - It sends nothing when the last close is missing, the two price sources disagree, Webull's price of a held stock is far from the last close (a split, or a wrong price), or it is after 10:30 New York or another day.
  - The limits that the user agreed to, never wider without a new yes: only what `dip_plan` names, sells only what is held, buys for at most $200 a night, all orders together (`CAP`), at most 3% beyond the live price (1, 2, then 3%), no order after 10:30 New York, exactly one cash account.
  - The key stands in the environment variables `WEBULL_APP_KEY` and `WEBULL_APP_SECRET`. The user types them into the environment's settings (they count from the next start of the session); never ask for them in the chat, never print them. The App Secret signs each request, so a network secret cannot hold it. The login (`~/.webull-token`) lasts 15 days from its last use; a new one needs a tap in the Webull app. Whether the key itself runs out is not known.
  - Checked without an account: the 9 kinds of request are the same as those of Webull's own SDK 3.1.4, signature included. The self-tests of `night.py` and `orders.py` catch 119 of 119 deliberately broken versions. On ten years of real prices with a pretend Webull (2,560 nights, also with $31 and with 5, 15 and 20% of the orders refused, half filled, lost or unanswered) it never bought twice, sold more than was held, passed the limit or did something that the plan did not say.
  - Checked with the account (30 Dec 2026): Webull's preview takes the program's own order messages, sales of 0.0116 to 0.711 shares ($0.50 and up) and buys of 0.7 and 1.37 shares. The preview does not look at the cash. A round trip of $2 to $6 costs about 0.5% because cents are rounded up. Not known yet: whether the money of a sale can be used at once, and which code a repeated order number gets.
- **Why no order went through at 20:41 on 29 Dec 2026.** SOXL is a 3x fund. Since 16 Mar 2025 the Thai SEC lets ordinary investors trade leveraged funds only up to 2x (read in search summaries, the pages themselves could not be opened), so Webull refuses it, in the app too, and another Thai broker would probably do the same. The user chose the 2x fund USD instead. Webull refused that one until the user switched on "Leveraged & Inverse ETFs trading" in the app; then their own order of 0.711 shares filled at once (21:41 Thai, 44.65, fee about 0.107%). `get_instruments` shows `etf_leveraged_factor`, `fractionable` and `status` at any hour: read it before a ticker goes into the plan.
- **Instructions work** (tried 29 Dec 2026, 21:48-21:51 Thai, with one that was revoked at once): the answer has an https link that opens the order in the app, no warnings, and it stays valid for 3 days, so revoke what was not confirmed. The link holds the account number: only in the user's email and chat. Not known yet: whether a fraction of a share is taken before the open (Webull's help page says only in regular hours).
- What Webull refuses, in the order it checks:

| Code | Meaning | What to do |
|---|---|---|
| `OPENAPI_LEVER_REVERSE_ETF_LIMIT` | a 3x fund | never order it |
| `OPENAPI_IS_TH_FIRST_ETF_PLACE` | leveraged funds are switched off | the user switches them on in the app |
| `OPENAPI_FRACTION_V2_LIMIT_ORDER_QUANTITY_TOO_SMALL` | under 1 share the limit must fill at once: a buy at or above the ask, a sell at or below the bid | again with the live price and the plan's 3% or 5% |
| `OPENAPI_ORDER_BUYING_POWER_NOT_ENOUGH` | limit x shares + fee is more than the cash | shares = cash / (1.0011 x limit) |

- Of the 301 stocks that traded $400M or more a day on 29 Dec 2026 Webull takes all, but no part of a share of COIN: `WHOLE_ONLY` in `night.py` leaves it out. Webull writes BRK-B as `BRK B`.
- **USD fund test** (real 21:35 prices, Apr 2016 to Dec 2026, whole pot, fee and half of a 0.16-0.18% bid-ask gap taken off each side; the fund alone, without the stock trades): 418 rounds, +1.25% (t 5.3), 67% won, 2.05 won per 1 lost, 1 in 10 lost 4.6% or more, worst -24%, +55% a year, deepest -33%, 17 months under a peak, only 2022 below 0 (-20%). Without the 10 best +0.92%. SOXL the same way: +1.92%, 67%, 2.15, +96%, -43%. QLD: +0.56%, 66%, 1.78, +23%, -25%. By kind of night: VIX 20 or more +2.45% (73%, 1 in 10 -3.1%, worst -14%); under 20 with a first fall of 0.5% or more +1.32% (73%, -5.5%, -24%); a smaller fall +0.26% (59%, -4.9%, -19%; not clear of luck). At opening prices 2007-10 +17% a year, -43%; 2010-16 -4% a year, -49%. In 2016-20 USD often had no trade in the 21:35 bar, then the next one was used. The test of the whole plan stands under "The plan in use".

## Records (since 29 Dec 2026)

- Google Sheet "Day Trader" (the user's own; its id stands in the nightly task). Dashboard and Settings work themselves out. In Trades (one row a trade) columns F, G, H, N, S and T are formulas, in Nights (one row an evening: date, pot before the orders, dollars put in, plan) E to J, all filled in down to row 1001: write exact cells, never append rows, never change the figures of an older trade. One exception: when only a part of a holding is sold, its open row is split in two, the part that was sold and the part that stays, with the same price, date and sums.
- iPhone widget "Day Trader" (a private artifact of the user, made with the iphone-widget-builder skill). Its source and figures are in `day-trader-widget/`, kept out of git (`.gitignore`) because this repo is public. Only `data.json` changes: the nightly task writes it after the plan email and again once the orders are done.

## The old breakout plan (switched off on 29 Dec 2026)

Kept for questions about past trades. Use it for a new trade only if the user asks for it, and say that it loses money in the long run.

US market opens 21:30 in winter (Nov–Mar) and 20:30 in summer. Times below are winter; subtract 1 hour in summer.

| Time | Step |
|---|---|
| 21:30–22:00 | Opening range forms. Do nothing. |
| 22:01 | Scan (`python momentum_scanner.py`). Note each passing ticker's 30-min range high/low. |
| 22:00–22:30 | Buy only when price breaks the range **high**: the **first** passing ticker to break (if several break in the same minute, the tightest stop %). One trade a night. Stop = range **low**, set immediately. Chosen 24 Dec 2026: waiting for one pre-picked ticker gave about half the trades (13 vs 25 in 55 days) and less total profit (+30% vs +44%). |
| +1R | Sell everything (1R = entry − stop). Chosen 22 Dec 2026: a 128-rule exit test (16 trades, 1000x bootstrap) put sell-all-at-1R at +1.38%/trade vs +1.30% for sell-half, and it is one order instead of two. |
| 23:30 | Sell everything left. Never hold overnight. |

`backtest.py` still simulates the older sell-half-at-1R exit (within ~0.1%/trade of sell-all).

**Long-run result (29 Dec 2026). It overrides every profit figure below.** On all 2,761 nights from January 2016 to December 2026 (Alpaca 1-minute bars, the same rules, first-30-minute volume standing in for rvol, vanished stocks included) this plan averaged **−0.46%/trade** after Dime fees: 1,196 trades, 40% wins, 0.64 won per 1 lost, about −0.1% before fees. Every year lost money except 2018 (+0.04%); 2026 −0.17% (April–June +0.5%, October–December +0.7%). Trading it only while its last 10–80 trades were winning did worse, not better. The +1.5% to +1.9% figures below come from October–December 2026, the quarter the rules were chosen on; none of 26,544 other rule and exit combinations beat luck on an earlier 166-night sample. The user traded it with real money until 29 Dec 2026. Quote −0.46%, not the figures below, for what to expect: about −5 THB a trade at 32 USD, −1 THB at $7. A plan with this average still ends 20 trades ahead about 1 time in 4, so a good run is not proof.

**Selling at +3% does not save it** (30 Dec 2026, asked by the user). Rebuilt on 1-minute prices: 1,369 trades since March 2016, Webull's fee of 0.22% a round trip, bid-ask gap not counted; first-30-minute volume of 18% of an average day stands in for rvol; only companies that once traded $75M+ a day.

| Way to sell | A trade | Won | Whole pot a year | Deepest |
|---|---|---|---|---|
| +1R, stop, 23:30 (the plan) | −0.28% (−0.06% before fees) | 44% | −39% | −99% |
| +3%, stop, 23:30 (21% get there) | −0.22% | 47% | −32% | −98% |
| +3% or the stop, held over the nights | −1.42% | 44% | −75% | −100% |
| +3%, no stop, however long | +1.60% | 97% | +5% (−11 to +50% by the starting night) | −71% |

In the last row 19% of the trades wait over a month, 62 over a year and 55 never got there (worst −99%), so the pot is stuck in about 3 trades a year. The present plan's fund sold at +3% makes +0.67% a round instead of +1.27%, alone +26% a year instead of +57%.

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
| `price` | ≥ 2 USD | Dime charges $0.01/share under $6.67 — ~1% round trip at 2 USD, 7%+ on pennies |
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

## Other plans (`night.py`, 29 Dec 2026)

The user's rules (29 Dec 2026): real money only for a plan whose wins add up to more than its losses after fees, no trial period, at least 4 nights with an order a week. They turned down panic nights (that email task, which also covered the Fed evenings, is off) and Thai stocks: don't bring those up again. All tests below: whole US market including vanished stocks, 1-minute SIP prices 2016–2026 (Alpaca), 0.35% per round trip (Dime 0.321% + slippage), decisions made only from prices known at the time.

| Plan | Trades | Average | Won | Won per 1 lost | Real money? |
|---|---|---|---|---|---|
| **Panic night**: bought 21:33 Thai, sold the next night 21:31 | 107 in 11 years | +2.93% (t 4.4) | 69% | 3.15 | Passed, 10–17 nights a year; declined by the user |
| Panic night, sold the same night 23:28 | 107 | +1.10% (t 2.3) | 58% | 1.87 | Works, but earns less |
| **Fed night**: SOXL bought 23:28 the evening before a Fed decision, sold 21:31 the next night | 88 in 11 years | +1.12% (t 2.7) | 65% | 2.28 | Passed, 7 evenings in 2027; email off |
| Breakout plan above (22:00) | 1,196 on 2,761 nights | −0.46% (±0.19) | 40% | 0.64 | Loses in the long run: only 2018 was above 0 (+0.04%), 2026 −0.17%. The 8 live trades of December 2026 came in a good quarter (+0.69% on the test) |
| Overnight, Webull 0.10% / Dime | every night for 2 years | | | 1.02–1.05 / 0.93–0.96 | No |

- **SOXL on its own**, bought the night after a down QQQ close and sold after an up close: 9 of 11 years above 0, +0.71% a round without the 10 best, worst single night −26%. With all the money +64% a year and −84% on the way; TQQQ simply held made +36% and −82%. Buying anywhere between 21:30 and 23:25 gives +0.95 to +1.13%. A first fall under 0.5% made +0.40% a round, 0.5% or more +1.35%. The night after an up close SOXL made −0.40%.
- **Panic night** (`python night.py panic`, from 8:57 New York; about a minute). Among stocks trading ≥$50M/day (price ≥5 USD), at least 2% must be down 10%+ over 5 days and trade 2%+ lower before the open. Then buy, with equal money, the 3 deepest gaps among those trading ≥$150M/day, price ≥$6.67, down 3%+ yesterday, trading 3%+ lower, ATR(14) ≤11%.
  - Buy by hand 21:31–21:35 Thai: 21:33 +2.9%, 21:45 +2.4%, 22:00 +2.0%, 23:28 +1.5%. Sell everything the next trading night at 21:31, whatever the price. A stop, a profit target, or waiting 2–3 nights did not do better. An open position is sold first; a new panic night can then be bought with the same money.
  - Average win +6.2%, average loss −4.4%, worst −13%; 32% of the nights made 5% or more, 13% lost 5% or more. Every year with trades ended above 0 (none in 2017), the last 30 nights +2.6%. One small account: about +30% a year, deepest fall −20%. 65 separate falls, so the average is uncertain: 95% range +1.8 to +4.1%.
  - Decided at 9:00, 9:15 or 9:25 New York gives the same result. The live program picks the same nights as the test (106 of 107) and the same stocks (104 of 106).
  - Do not loosen the 2%: nights with 1–2% were weak and negative in 2024–26, smaller falls and falls that build up during the night lost money.
- **Fed night.** The pre-Fed rise is documented by the New York Fed (Lucca and Moench); here TQQQ made +0.66% and QQQ 0.00% on the same evenings. Evenings to buy in 2027 (Thai date): 26 Jan, 16 Mar, 27 Apr, 8 Jun, 27 Jul, 14 Sep, 16 Nov (no policy decision in October or December). Holding through the decision itself adds risk, not profit.
- **Funds instead of stocks on panic nights:** SOXL +3.3% (64% won, worst −23%), no better than the 3 stocks. Single-stock 2x funds: only half of the picks have one, their bid-ask gap costs another 0.65% a round trip, and at real quotes they made +2.2% (t 0.7, worst −40%) against +2.7% for the stocks.
- **Trading every night does not work.** On the 2,654 nights that were not panic nights: about 860 groups of stocks (opening gap, move since the open, 5-day move, volatility; bought 21:35, 22:01 or 23:28, sold 23:28 or at the next open) gave 36 above 0, none beyond luck; a model using all signals together, one stock a night, made −0.05% sold at the next open and −0.3 to −0.5% sold the same night. Same-day options on SPY and QQQ (real prices, $0.55 + VAT a contract each way, 921 trades since March 2024) lost 2–21% a trade in 23 of 24 simple versions; the other made +4.5% (t 0.4).
- **More every-night ideas, 29 Dec 2026, none good in both halves of the years:** 10,620 "ladders" (a stock bought every night and held 1–10 nights, picked by 31 signals or by events such as gaps, breakouts and pullbacks), 576 ways to buy at the close and sell at the open (at best +0.28% before fees), models over the whole market for 2, 3 and 5 nights, 6,336 ways to pick a leveraged sector fund (the best 20 of one half lost in the other), 60 leveraged funds on nights after an up close (none above the fee in both halves). The most traded stock among those up 50%+ in 6 months held 2 nights made +0.27% a trade (t 1.6), but its profit comes from 2020, 2023, 2024 and 2026 and it once fell 71%.
- **Triple funds every night** (TQQQ, SQQQ, SOXL, SOXS; bought 21:35–23:00, sold 22:30, 23:30, the close or the next open; 7 signals): 2,088 rules, 206 above 0 in 2016–21, none good in both 2016–21 and 2022–26 (luck alone would give about 9). The best 25 of the first half made −0.10% in the second.
- **Short trades inside the evening** (a model on 1-minute prices looks for the next 15, 30 or 60 minutes): the first strong signal of a night made between −0.7% and +0.4% after fees, never beyond luck.
- **Headlines did not help** the breakout plan: 81 trades since May 2026 (the free archive starts there) made −0.2 to −0.3% with own headlines and −0.1% without.
- **After-hours dips, bought around 07:30 Thai and sold at the open, are a trap in the data:** bar prices show +1.5% on almost every night, but most of those dips are single small odd trades. At the real ask the same kind of nights lost 1.1% (80 checked against quotes). Any after-hours idea has to be tested on quotes, not bars.
- **Opening range breakout, tested again on 29 Dec 2026 because the user asked.** Not adopted.
  - On its own: the 20 stocks with the most volume in the first 5, 10, 15 or 30 minutes (first candle up), bought at the break or by hand 2 minutes later, 4 stops, 4 targets, sold 23:28, at the close or at the next open. 9,216 rules, 7 above 0 in both 2016–21 and 2022–26, none with t above 1.5 in both. The popular version (5 minutes, stop at 10% of ATR, held to the close) made 0.0% before fees. On SOXL, TQQQ, SQQQ, SOXS, QQQ and SMH: 3,240 rules, 48 above 0 in both halves, none clear.
  - Inside the plan: SOXL bought in calm markets only when it breaks the high of its first 5–30 minutes gave +38 to +47% a year against +44%, one more part at the break +47 to +49% with a deeper fall, all rounds only at the break +16 to +30%. TQQQ on the same nights showed the opposite of SOXL. Normal stock dips bought only at the break earned 12–53% less in total; extra trades made +0.03 to +0.30% instead of −0.14%, but on 38–68% fewer nights.
  - Nights with a break do end better, but most of that gain is gone by the time the break is seen. It would also keep the user at the screen until 22:30.
- **Tested on 30 Dec 2026, when the program could trade by itself, all rejected** (1999–2026 in four eras, 2x funds simulated before 2007):
  - Another 2x fund for the chip fund on dip nights: the strongest of 9 to 20 sectors (35 ways) and the order split over 2 or 3 funds (5 ways) earned less in 2016–26. Dips of 30 other funds on nights when the money waits (180 ways): −0.2 to −0.7% a round.
  - More stocks a night (144 ways: 1 to 20 new ones, 5 to 33% of the pot each): the dips ranked 2 to 20 earn as much as the first (+0.2 to +1.7%), but they take the money that the chip fund needs after the same falls.
  - A stop order for the chip fund on 30-minute prices (28 ways, 3 to 20% under the buy or under the highest price since): never more profit (5% under the buy: +29% a year instead of +56%), and the few that made the deepest fall smaller cost a third of the profit or more. So no stop.
  - Trading at 03:55 Thai on the signal of the same day: buying then gave +1, +9 and −2 points a year (2007–16, 2016–21, 2022–26), with deeper falls; selling then is clearly worse.
  - Selling the fund after chips close up, after the fund itself does, or after chips and QQQ both do (20 ways): −2 to +6 points a year for the whole pot, 17% or more chance of luck.
  - A brake (real money only while the last 60 rounds on paper made money together): in 1999–2007 it saved 8 points a year on 19 funds, later it cost 0 to 2. For chips the fall was still −77%. An option, not needed for the plan.
- **Other things Webull sells, tested on 30 Dec 2026 because the user asked, none adopted** (Oct 2016–Dec 2026, 0.39% a round trip; the chip fund on the same 400 dip rounds: +1.02% in 2016–21, +1.67% in 2022–26, alone +57% a year, −35%):
  - 2x fund of one stock on the same dips: NVIDIA +1.7 / +2.3%, but only hindsight picks it. Picked by a rule known that day (most traded, or strongest over 63–252 days among the 10–50 most traded, 21 ways) the best made +70% a year with a fall of −63% (t 1.1 against the chip fund: can be luck).
  - Bitcoin 2x on the same dips +3.0 / +1.1% (t 1.3 against the chip fund). Held on waiting nights while above its 20–200-day average it earned in 2017 and 2020, about 0 since 2022; the real fund BITX once fell 93%.
  - Ether and volatility funds (SVXY, SVIX, VXX) earn less than the chip fund. Own dips on waiting nights: 29 of 29 funds below 0 in 2022–26. The strongest big stock held through the waiting nights: the pot shrank 15 to 76% a year in all 12 ways.
  - Options: one contract at the money costs $380 to $1,160 (SPY, QQQ, NVDA, SMH, USD fund), too big for a small pot; same-day ones lost (above).
  - Simply held since Oct 2016 (a year / deepest): QQQ +19 / −36, TQQQ +34 / −82, USD fund +42 / −78, gold +10 / −35. Income fund JEPQ +14 since May 2022, QQQ +17 in the same time.
  - Idle dollars: news of 2025 says Webull Thailand pays 3.5–4% a year ("Daily Interest"); the rate now and how to switch it on were not checked (webull.co.th is not reachable from here).
- **Gold robots (EA on MT5), tested on 30 Dec 2026 because the user asked, not adopted.** Real gold prices Oct 2016–Dec 2026, a cheap spread of 0.01% a round trip, every rule scaled to the plan's deepest fall of 37%:
  - 186 rules (moving averages, channel and day-range breakouts, RSI, opening range): the best one with hindsight +28% a year, the middle ones +1 to +4%, none near the plan's +69%.
  - 36 grid and martingale robots (add at every 0.3–1% against you, close all at +0.3%): 90–99% of the rounds closed in profit, and every one lost the whole account, the mildest 8 times in 11 years, the typical one after a month.
  - The smallest usual order, 0.01 lot, is 1 ounce (about $3,560): a small pot is gone after a move of about 1%. Foreign MT5 brokers have no Thai licence; the legal way is TFEX (Mini Gold Online Futures, about 11,400 THB margin in Nov 2026, from a web search).
- **Best moment to buy the chip fund** (30 Dec 2026, 432 rounds since April 2016, 5-minute prices): 21:30 to 22:00 is the same within luck, 22:30 earns 0.15 points less a round, 03:55 Thai 0.4 less, in both halves of the years. Weekdays and months: no difference beyond luck.
- **The fund or a single stock** (30 Dec 2026, the same 400 rounds, after costs; average, won, worst): the chip fund +1.27%, 68%, −25%; the most traded stock of the day +0.75%, 59%, −20%; any one of the 10 most traded +0.45%, 55%, −56% (GME); QLD +0.59%, 64%, −19%; chips without the 2x (SMH) +0.50%, 65%, −12%.
- **Why not scan all 11,800 listed names every night** (30 Dec 2026, asked by the user). 235 of 5,656 companies trade $500M+ a day and all of them are in the nightly 700. A list renewed every 3 months missed the plan's pick on 13 of 775 nights in ten years; those 13 lost 2.25% on average.
  - The stock-dip rule by the money traded a day (the most traded stock that passes, after the fee, before the bid-ask gap): $500M+ +1.28% (t 4.7, 775 trades), $100–500M +0.08%, $20–100M +0.68%, under $20M +0.77%. The middle gap at 21:35 on 29 Dec (12 companies each) was 0.09, 0.23, 0.99 and 1.85%, so only the first group earns something. The price table holds companies that once traded $75M+ a day, so the figures of the small groups are, if anything, too good.
  - The fund rule with each of 527 funds that trade $20M+ a day and have ten years of prices (closed funds missing): only SOXL beats USD in both halves, and Webull refuses it; 462 lose after costs. Of 280 younger funds 10 did better on the same rounds, all 2x funds of one stock, known only afterwards. Funds bought on their own dips: −0.04% a trade.
- **How often the plan holds the fund** (2,560 nights since Oct 2016): all the free money on 26%, half of the pot on 35%, nothing on 39%. A dip round lasts 1.7 nights on average, 58% of them one night, the longest 9.
- **Testing the plan:** take TIP with its dividends (Adj Close), as `night.py` does. With the plain close the rate rule is shut too often (320 rounds instead of 400); the three bullets above had that fault at first and were corrected on 30 Dec 2026.
- **Also rejected:** pre-market day trades, dips in the Thai-daytime session (worked until March 2026, about 0 since), nights after a panic, one industry falling alone, SOXL or TQQQ every night, other calendar nights (inflation, jobs report, month end, holidays), the mirror image when many stocks soar, SOXL held through the Fed decision.
- **Overnight** (`python night.py overnight`, start by 11:20 New York). Among stocks trading ≥$300M/day at ≥$6.67, the 3 that have risen most from today's open at 11:30 New York, sold at the next open: +0.37% a night before fees over 2 years, −0.8% over the last 60 nights (the script prints that as SCORE). Only worth a look at a commission-free broker while the score is above 0.
- The same money can only be in one plan: on a panic night take no breakout trade.
- News without a login, read with `curl` (Python's default user agent gets a 403): this week's calendar `https://nfs.faireconomy.media/ff_calendar_thisweek.json` (Forex Factory, New York time) and the last 100 headlines `https://www.financialjuice.com/feed.ashx?xy=rss`. Use them to explain a night, not to pick or drop a stock.

## Sizing and fees

- Breakout plan: risk per trade ≤ 1–2% of the account: shares = (account × 1%) ÷ (entry − stop).
- Dime: 0.15% per side rounded up to a whole cent, + 7% VAT, about $0.01 more on a sale (the user's receipt of 9 Dec 2026); reviews mention $0.01/share under $6.67, not confirmed on Dime's own page. First US trade each month free. Keep money in USD between trades to avoid FX each time.
- Show results in R and in both USD and THB (fetch `THB=X` from Yahoo for the rate).
- The breakout plan loses money in the long run: don't suggest it or top-ups for it. The sizes of the plan in use are in its table. Tell the user when the pot without top-ups is 25% below its highest point, and again at 37%, the deepest fall of the ten-year test: below that the plan does not work as tested.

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
