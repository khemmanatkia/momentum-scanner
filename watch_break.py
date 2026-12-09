"""Usage: python watch_break.py HH:MM TICKER=H ...  — exits printing BREAK when any ticker's latest 1m close > H (a wick above H that falls back is ignored), else DEADLINE (Thai time)."""
import sys, time, datetime as dt, zoneinfo
import yfinance as yf
dl = sys.argv[1]; lv = {a.split("=")[0]: float(a.split("=")[1]) for a in sys.argv[2:]}
bkk = zoneinfo.ZoneInfo("Asia/Bangkok")
while True:
    now = dt.datetime.now(bkk)
    try:
        d = yf.download(list(lv), period="1d", interval="1m", progress=False, group_by="ticker")
        for t, h in lv.items():
            x = d[t].dropna().tail(1)
            if not x.empty and x["Close"].iloc[-1] > h:
                print(f"BREAK {t} > {h} last {x['Close'].iloc[-1]:.2f} at {now:%H:%M}", flush=True); sys.exit(0)
    except Exception as e:
        print("err", e, flush=True)
    if now.strftime("%H:%M") >= dl:
        print(f"DEADLINE no breakout by {dl}", flush=True); sys.exit(0)
    time.sleep(60)
