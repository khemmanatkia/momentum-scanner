"""Poll a ticker every 60s; exit with a message when it hits target/stop or the deadline (Bangkok time)."""
import sys, time, datetime as dt
import yfinance as yf
t, target, stop, deadline = sys.argv[1], float(sys.argv[2]), float(sys.argv[3]), sys.argv[4]
tz = dt.timezone(dt.timedelta(hours=7))
while True:
    now = dt.datetime.now(tz)
    try:
        b = yf.download(t, period="1d", interval="1m", progress=False, auto_adjust=True, multi_level_index=False)
        hi, lo, last = b.High.iloc[-3:].max(), b.Low.iloc[-3:].min(), b.Close.iloc[-1]
        if hi >= target: print(f"HIT TARGET {t} high {hi:.2f} >= {target} last {last:.2f} at {now:%H:%M}"); break
        if lo <= stop: print(f"HIT STOP {t} low {lo:.2f} <= {stop} last {last:.2f} at {now:%H:%M}"); break
    except Exception as e:
        last = float("nan"); print("fetch error", e, flush=True)
    if now.strftime("%H:%M") >= deadline: print(f"DEADLINE {t} last {last:.2f} at {now:%H:%M}"); break
    time.sleep(60)
