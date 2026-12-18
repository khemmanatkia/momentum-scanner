"""Usage: python watch.py TICKER TARGET STOP [HH:MM]
Poll every 60s; exit with a message on target, stop, or the deadline.
Deadline defaults to 11:28 New York time (23:28 Thai in winter, 22:28 in summer);
an explicit HH:MM is Thai time."""
import sys, time, datetime as dt, zoneinfo
import yfinance as yf

BKK, NY = zoneinfo.ZoneInfo("Asia/Bangkok"), zoneinfo.ZoneInfo("America/New_York")


def ny_deadline(hhmm, now=None):
    """Today's New York HH:MM as a Thai-time HH:MM string, so daylight saving is handled."""
    d = (now or dt.datetime.now(NY)).astimezone(NY)
    h, m = map(int, hhmm.split(":"))
    return d.replace(hour=h, minute=m, second=0, microsecond=0).astimezone(BKK).strftime("%H:%M")


def main():
    t, target, stop = sys.argv[1], float(sys.argv[2]), float(sys.argv[3])
    deadline = sys.argv[4] if len(sys.argv) > 4 else ny_deadline("11:28")
    while True:
        now = dt.datetime.now(BKK)
        try:
            b = yf.download(t, period="1d", interval="1m", progress=False, auto_adjust=True, multi_level_index=False)
            hi, lo, last = b.High.iloc[-3:].max(), b.Low.iloc[-3:].min(), b.Close.iloc[-1]
            if hi >= target: print(f"HIT TARGET {t} high {hi:.2f} >= {target} last {last:.2f} at {now:%H:%M}"); break
            if lo <= stop: print(f"HIT STOP {t} low {lo:.2f} <= {stop} last {last:.2f} at {now:%H:%M}"); break
        except Exception as e:
            last = float("nan"); print("fetch error", e, flush=True)
        if now.strftime("%H:%M") >= deadline: print(f"DEADLINE {t} last {last:.2f} at {now:%H:%M}"); break
        time.sleep(60)


if __name__ == "__main__":
    if sys.argv[1:] == ["--test"]:
        assert ny_deadline("11:28", dt.datetime(2026, 12, 17, 9, 0, tzinfo=NY)) == "23:28"  # winter
        assert ny_deadline("11:28", dt.datetime(2027, 3, 15, 9, 0, tzinfo=NY)) == "22:28"   # after DST starts
        assert ny_deadline("10:30", dt.datetime(2027, 3, 15, 9, 0, tzinfo=NY)) == "21:30"
        print("self-test OK")
    else:
        main()
