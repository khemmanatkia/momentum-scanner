"""Usage: python watch_break.py [HH:MM] TICKER=H ...
Exits printing one line per ticker that triggered in the same poll:
  BREAK  - latest 1m close above H (a wick above H that falls back is ignored)
  NEAR   - latest 1m close within NEAR_PCT below H, a heads-up to get the order ready.
           Write TICKER=H! when restarting so a ticker that already got its NEAR line only reports BREAK.
Else DEADLINE. Restart it for the tickers left.
Deadline defaults to 10:30 New York time (22:30 Thai in winter, 21:30 in summer);
an explicit HH:MM is Thai time."""
import sys, time, datetime as dt
import yfinance as yf
from watch import BKK, ny_deadline

NEAR_PCT = 0.3


def check(close, h, near_sent):
    if close > h:
        return "BREAK"
    if not near_sent and close >= h * (1 - NEAR_PCT / 100):
        return "NEAR"


def main(args):
    dl = args.pop(0) if args and "=" not in args[0] else ny_deadline("10:30")
    lv = {a.split("=")[0]: (float(a.split("=")[1].rstrip("!")), a.endswith("!")) for a in args}
    while True:
        now = dt.datetime.now(BKK)
        try:
            d = yf.download(list(lv), period="1d", interval="1m", progress=False, group_by="ticker")
            hits = []
            for t, (h, near_sent) in lv.items():
                x = d[t].dropna().tail(1)
                kind = None if x.empty else check(x["Close"].iloc[-1], h, near_sent)
                if kind:
                    hits.append(f"{kind} {t} {'>' if kind == 'BREAK' else 'near'} {h} last {x['Close'].iloc[-1]:.2f} at {now:%H:%M}")
            if hits:
                print("\n".join(hits), flush=True); sys.exit(0)
        except Exception as e:
            print("err", e, flush=True)
        if now.strftime("%H:%M") >= dl:
            print(f"DEADLINE no breakout by {dl}", flush=True); sys.exit(0)
        time.sleep(60)


if __name__ == "__main__":
    if sys.argv[1:] == ["--test"]:
        assert check(61.17, 61.16, False) == "BREAK"
        assert check(60.98, 61.16, False) == "NEAR"   # 18 Dec KMX: heads-up at 22:23 instead of nothing until 22:27
        assert check(60.98, 61.16, True) is None
        assert check(60.80, 61.16, False) is None
        print("self-test OK")
    else:
        main(sys.argv[1:])
