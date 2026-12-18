"""Usage: python watch_break.py [HH:MM] TICKER=H ...
Exits printing one BREAK line for every ticker whose latest 1m close is above H in the same poll
(a wick above H that falls back is ignored), else DEADLINE. Restart it for the tickers left.
Deadline defaults to 10:30 New York time (22:30 Thai in winter, 21:30 in summer);
an explicit HH:MM is Thai time."""
import sys, time, datetime as dt
import yfinance as yf
from watch import BKK, ny_deadline

args = sys.argv[1:]
dl = args.pop(0) if args and "=" not in args[0] else ny_deadline("10:30")
lv = {a.split("=")[0]: float(a.split("=")[1]) for a in args}
while True:
    now = dt.datetime.now(BKK)
    try:
        d = yf.download(list(lv), period="1d", interval="1m", progress=False, group_by="ticker")
        hits = []
        for t, h in lv.items():
            x = d[t].dropna().tail(1)
            if not x.empty and x["Close"].iloc[-1] > h:
                hits.append(f"BREAK {t} > {h} last {x['Close'].iloc[-1]:.2f} at {now:%H:%M}")
        if hits:
            print("\n".join(hits), flush=True); sys.exit(0)
    except Exception as e:
        print("err", e, flush=True)
    if now.strftime("%H:%M") >= dl:
        print(f"DEADLINE no breakout by {dl}", flush=True); sys.exit(0)
    time.sleep(60)
