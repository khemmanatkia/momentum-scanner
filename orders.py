"""Sends the nightly plan (night.py dip) to Webull Thailand by itself.

    python orders.py                     # look only: the account and tonight's plan; nothing is sent
    python orders.py login               # waits up to 30 minutes for the user to approve the login in the Webull app
    python orders.py go                  # REAL MONEY: sends tonight's orders at 9:35 New York and tries again what is not done, until 10:30
    python orders.py go --without NVDA   # the same, but this stock is not bought tonight; works without go too
    python orders.py --test              # self-check (no internet)

Not investment advice.
"""
import base64
import datetime as dt
import fcntl
import hashlib
import hmac
import json
import math
import os
import pathlib
import re
import sys
import time
import uuid
from decimal import ROUND_DOWN, ROUND_UP, Decimal
from unittest import mock
from urllib.parse import quote

import requests

import night
from watch import NY


HOST = "api.webull.co.th"
TOKEN = pathlib.Path.home() / ".webull-token"  # outside the repository, which is public
CAP = Decimal(200)  # dollars: the most that all buys of one night may spend
ROOM = "0.01", "0.02", "0.03"  # how far beyond the live price the first, the second and every later try may fill
FEE = Decimal("1.0011")  # 0.10% + 7% VAT
LAST = "10:30"  # New York; the later after the open, the less the plan made in the ten-year test
ENDED = "FILLED", "CANCELLED", "FAILED"
CENT, PART = Decimal("0.01"), Decimal("0.0001")


class Refused(Exception):
    """Webull said no, so nothing happened."""

    def __init__(self, status, code, text):
        super().__init__(f"{status} {code} {text}".strip())
        self.status, self.code = status, code


class NoAnswer(Exception):
    """Nobody knows whether it happened, or it cannot happen yet."""


class Over(Exception):
    """Trying this order again tonight does not help."""


def signature(secret, path, params, raw):
    """The rule of Webull's own SDK (webull-openapi-python-sdk 3.1.4). params: signed headers and the query, raw: the body as it is sent."""
    text = "&".join([path, *(f"{k}={v}" for k, v in sorted(params.items())), *([hashlib.sha256(raw.encode()).hexdigest().upper()] if raw else [])])
    return base64.b64encode(hmac.new(f"{secret}&".encode(), quote(text, safe="").encode(), hashlib.sha256).digest()).decode()


class Webull:
    def __init__(self, key, secret):
        self.key, self.secret, self.token, self.id = key, secret, None, None

    def call(self, path, query=None, body=None, **head):
        raw = None if body is None else json.dumps(body, separators=(",", ":"))
        signed = {"x-app-key": self.key, "x-timestamp": f"{dt.datetime.now(dt.timezone.utc):%Y-%m-%dT%H:%M:%SZ}", "x-signature-version": "1.0", "x-signature-algorithm": "HMAC-SHA256", "x-signature-nonce": uuid.uuid4().hex}
        head |= {**signed, "x-signature": signature(self.secret, path, {**signed, "host": HOST, **(query or {})}, raw), "x-version": "v3", "Content-Type": "application/json"}
        if self.token:
            head["x-access-token"] = self.token
        try:
            r = requests.request("POST" if raw else "GET", f"https://{HOST}{path}", params=query, data=raw, headers=head, timeout=15, allow_redirects=False)
            answer = r.json() if r.content else {}
        except (requests.RequestException, ValueError) as e:
            raise NoAnswer(type(e).__name__) from None  # its text would show the account number
        if r.status_code >= 500 or r.status_code == 429:  # broken, or asked too often
            raise NoAnswer(f"HTTP {r.status_code}")
        if r.status_code >= 300:
            raise Refused(r.status_code, answer.get("error_code", ""), answer.get("message", ""))
        return answer

    def get(self, path, **query):
        """Reading twice does no harm, so a hiccup is asked again."""
        for pause in (2, 5, 0):
            try:
                return self.call(path, query)
            except NoAnswer:
                if not pause:
                    raise
                time.sleep(pause)

    def login(self, minutes=0):
        """True once Webull lets this program in. The login lasts 15 days and every use renews it; a new one has to be approved in the
        Webull app within 5 minutes, so ask again until the time is up."""
        end = time.time() + 60 * minutes
        while True:
            old = TOKEN.read_text() if TOKEN.exists() else ""
            try:
                t = self.call("/auth/tokens/create", body={"token": old} if old else {})
            except Refused:
                if not old:
                    raise
                TOKEN.write_text("")  # the key was reset: the old login is worth nothing
                continue
            if t["status"] == "PENDING":
                print("APPROVE THE LOGIN IN THE WEBULL APP NOW", flush=True)
            while t["status"] == "PENDING" and time.time() < end:
                time.sleep(5)
                t = self.call("/auth/tokens/check", body={"token": t["token"]})
            TOKEN.touch(0o600)
            TOKEN.write_text(t["token"] if t["status"] in ("NORMAL", "PENDING") else "")
            if t["status"] == "NORMAL":
                self.token = t["token"]
                return True
            if time.time() >= end:
                return False
            time.sleep(5)

    def open(self):
        found = self.get("/trading/accounts/list")
        found = [a["account_id"] for a in found if a["account_class"] == "INDIVIDUAL_CASH"]
        if len(found) != 1:
            sys.exit(f"{len(found)} cash accounts instead of 1: nothing sent")
        self.id = found[0]

    def cash(self):
        assets = self.get("/trading/assets/balances/get", account_id=self.id)["account_currency_assets"]
        return next(Decimal(a["buying_power"]) for a in assets if a["currency"] == "USD")

    def held(self):
        """{ticker: (shares, last price)}"""
        rows = self.get("/trading/assets/positions/list", account_id=self.id)
        return {p["symbol"].replace(" ", "-"): (Decimal(p["quantity"]), Decimal(p["last_price"] or 0)) for p in rows if p["instrument_type"] == "EQUITY"}

    def sent(self, since):
        """{(night, side, ticker, number): order}: this program's own orders since that day, the ended and the open ones"""
        found = {}
        for path, query in (("historical-orders", {"start_time": f"{since:%Y-%m-%d}T00:00:00.000Z"}), ("open-orders", {})):
            page, last = "", None
            while page != last:
                d = self.get(f"/trading/orders/{path}/list", account_id=self.id, **query, **({"pagination_key": page} if page else {}))
                for o in (o for x in d["data"] for o in x["orders"]):
                    if m := re.fullmatch(r"(\d{8})-(BUY|SELL)-(.+)-(\d+)", o.get("client_order_id") or ""):  # not one that was made by hand
                        found[m[1], m[2], m[3], int(m[4])] = o
                page, last = d["data"] and (d.get("pagination_key") or d.get("next_pagination_key")) or page, page
        return found

    def find(self, oid):
        """The order as it stands, or None if Webull does not know it."""
        try:
            return next(iter(self.get("/trading/orders/get", account_id=self.id, client_order_id=oid)["orders"]), None)
        except Refused as e:
            if e.status != 404:
                raise

    def place(self, oid, side, t, shares, limit):
        order = {"combo_type": "NORMAL", "client_order_id": oid, "instrument_type": "EQUITY", "market": "US", "symbol": t.replace("-", " "), "order_type": "LIMIT", "entrust_type": "QTY", "support_trading_session": "CORE", "time_in_force": "DAY", "side": side, "quantity": f"{shares.normalize():f}", "limit_price": f"{limit:f}"}
        self.call("/trading/orders/place", body={"account_id": self.id, "new_orders": [order]}, category="US_EQUITY")

    def settle(self, oid):
        """The order as it ended. What has not filled after 45 seconds is taken back."""
        for cancel in (True, False):
            end = time.time() + 45
            while time.time() < end:
                try:
                    o = self.find(oid)
                except (Refused, NoAnswer):
                    o = None  # the order may be in all the same: look again
                if o and o["status"] in ENDED:
                    return o
                time.sleep(2)
            if cancel:
                try:
                    self.call("/trading/orders/cancel", body={"account_id": self.id, "client_order_id": oid})
                except (Refused, NoAnswer):
                    pass  # it has just filled, or it never arrived: the next look tells
        raise NoAnswer(f"order {oid} is neither filled nor cancelled: look in the Webull app")


def filled(o):
    return Decimal(o.get("filled_quantity") or 0), Decimal(o.get("filled_price") or 0)


def spent(orders):
    return sum(q * p for q, p in map(filled, orders)) * FEE


def number(day, side, t, n):
    """Every try has its own fixed number, so that a second run of the same night finds what the first one did."""
    return f"{day:%Y%m%d}-{side}-{t}-{n}"


def trade(w, side, t, amount, dollars, live, day, book, tries):
    """Sends one order of the plan, at most `tries` times, each time what is still missing at a fresh price. Returns once it is done, else raises.
    book: {(side, ticker, number): order}, all that this run knows of tonight's orders. Before anything is sent, Webull is asked for that number."""
    why = None
    while True:
        book |= {key[1:]: o for key, o in w.sent(day).items() if key[0] == f"{day:%Y%m%d}"}
        mine = {n: o for (*who, n), o in book.items() if who == [side, t]}
        if any(o["status"] == "FILLED" for o in mine.values()):
            return
        n = max(mine, default=1)
        state = mine[n]["status"] if mine else "NEW"
        if state == "FAILED":
            raise Over(f"Webull took the order, then it FAILED: { {k: x for k, x in mine[n].items() if x and 'account' not in k} }")
        if state in ("CANCELLED", "REFUSED"):
            n, state = n + 1, "NEW"
        oid = number(day, side, t, n)
        if w.find(oid):  # a run before this one sent it, or its answer got lost
            book[side, t, n] = w.settle(oid)
            continue
        if not tries:
            raise NoAnswer(why)
        tries -= 1

        time.sleep(5)  # Webull may need a moment to free the money or the shares of the order before
        done = mine.values()
        if side == "SELL":
            have = w.held().get(t, (Decimal(0),))[0]
            shares = min(Decimal(str(amount)) - sum(filled(o)[0] for o in done), have)
            if shares < have:
                shares = shares.quantize(PART, ROUND_DOWN)
            if shares <= 0:
                if spent(done):
                    return
                raise Over("none held")
        else:
            if any(o["status"] == "UNKNOWN" for key, o in book.items() if key[0] == "BUY" and key[1] != t):
                raise NoAnswer("waits until it is known what became of the other buy")
            rest = CAP - spent(o for (kind, *_), o in book.items() if kind == "BUY")
            if rest < 1:
                raise Over(f"${CAP} is the limit of a night")
            for _ in range(12):  # the money of a sale may need a minute
                cash = w.cash()
                if cash >= Decimal(dollars) * 9 / 10:
                    break
                time.sleep(5)
            money = min(Decimal(str(amount)) - spent(done), cash, rest)
            if money < 1:
                if spent(done):
                    return
                raise NoAnswer("under $1 to spend")
        price = live(t)
        if not (price and price > 0):
            raise NoAnswer("no price: the market is closed, or both sources are late")
        room = Decimal(ROOM[min(n, len(ROOM)) - 1])
        if side == "SELL":
            limit = (Decimal(str(price)) * (1 - room)).quantize(CENT, ROUND_DOWN)
        else:
            limit = (Decimal(str(price)) * (1 + room)).quantize(CENT, ROUND_UP)
            shares = (money / (FEE * limit)).quantize(PART, ROUND_DOWN)
        if f"{now():%Y%m%d %H:%M}" > f"{day:%Y%m%d} {LAST}":  # the machine may have slept
            raise Over(f"too late, it is after {LAST} in New York")
        book[side, t, n] = {"status": "UNKNOWN"}
        try:
            w.place(oid, side, t, shares, limit)
        except Refused as e:
            book[side, t, n], why = {"status": "REFUSED"}, str(e)
            if state == "UNKNOWN":
                raise Over(f"{e}. It may be in all the same: look in the Webull app") from None
            if "QUANTITY_TOO_SMALL" not in e.code and "BUYING_POWER" not in e.code:
                raise Over(e) from None
            continue  # under 1 share the limit has to reach the market, and the price has moved on; or the money of a sale is not there yet
        except NoAnswer:
            pass  # settle() finds out whether it arrived
        book[side, t, n], why = w.settle(oid), f"not filled at a price up to {room:.0%} worse than the live one"


def go(w, todo, live, day):
    """Sends the orders, sales first; what is not done after 3 tries gets another one every 5 minutes until LAST."""
    book, told, tries = {}, set(), len(ROOM)
    while todo:
        again = []
        for order in todo:
            side, t, *_ = order
            try:
                trade(w, *order, live, day, book, tries)
            except Over as e:
                print(f"NOT DONE: {side} {t}: {e}", flush=True)
            except Exception as e:  # whatever it is, the other orders go on, and the next round asks Webull first
                again.append((order, str(e) if isinstance(e, (Refused, NoAnswer)) else repr(e)))
            for key, o in book.items():
                if key[:2] == (side, t) and key not in told and filled(o)[0]:
                    told.add(key)
                    print(f"{'BOUGHT' if side == 'BUY' else 'SOLD'} {o['filled_quantity']} {t} at {o['filled_price']}, commission {o.get('commission')}, fees {o.get('fees')}, {o.get('filled_time_at')}", flush=True)
        over, todo, tries = f"{now() + dt.timedelta(minutes=5):%H:%M}" > LAST, [order for order, _ in again], 1
        for (side, t, *_), why in again:
            print(f"{'NOT DONE' if over else 'AGAIN IN 5 MINUTES'}: {side} {t}: {why}", flush=True)
        if over:
            break
        if todo:
            time.sleep(300)


def now():
    return dt.datetime.now(NY)


def why_not(t, closes_until, last_session, source=""):
    if "DISAGREE" in source:
        return source
    if f"{t:%H:%M}" > LAST:
        return f"too late, it is after {LAST} in New York"
    if closes_until != last_session:
        return f"the last close of the plan is {closes_until}, but the market was open on {last_session}"


def account(w, day):
    """(cash, {ticker: (shares, the day they were bought, price)} of this program, the other tickers that are held), all as it was before tonight's
    own orders, so that a second run of the night makes the same plan. The fund is always this program's, a stock as far as this program bought it."""
    cash, held, own, today = w.cash(), w.held(), {}, f"{day:%Y%m%d}"
    for (night_, side, t, _), o in sorted(w.sent(day - dt.timedelta(45)).items(), key=lambda x: x[0]):
        (q, p), sign = filled(o), 1 if side == "BUY" else -1
        if night_ == today:
            cash += q * p * (sign + FEE - 1)
            held[t] = held.get(t, (0, p))[0] - sign * q, held.get(t, (0, p))[1]
        elif q:
            shares, since = own.pop(t, (0, night_))
            if shares + sign * q > 0:
                own[t] = shares + sign * q, since
    held = {t: x for t, x in held.items() if x[0] > 0}
    own |= {night.FUND: (math.inf, today)}
    return float(cash), {t: (float(min(own[t][0], q)), own[t][1], float(p)) for t, (q, p) in held.items() if t in own}, [t for t in held if t not in own]


def tonight(w, skip):
    """(the plan, all that there is to say about it, the day of the last close it knows, where the prices are from)"""
    cash, mine, others = account(w, now().date())
    c, v, source = night.dip_prices([*night.listed(700), *mine])
    plan = night.dip_plan(c, v, cash, mine, [*skip, *others])
    said = [night.market(c), night.report(plan), f"CHECK prices: {source}", *(f"NOT IN THE PLAN: {t} is held, the program will not touch it" for t in others)]
    for t, (_, _, p) in mine.items():
        if t in c and p and not 0.7 < p / c[t].iloc[-1] < 1.4:
            source = f"THE SOURCES DISAGREE: {t} is {p:.2f} at Webull, its last close is {c[t].iloc[-1]:.2f}. A split, or a wrong price"
    plan["orders"] = [(side, t, min(amount, mine[t][0]) if side == "SELL" else amount, dollars) for side, t, amount, dollars in plan["orders"]]
    return plan, "\n".join(said), c.index[-1].date(), source


def last_session():
    """The last finished trading day, from hourly prices: they are there even when the daily row is late."""
    today, days = now().date(), set()
    for hours in (lambda: night.bars(["QQQ"], (5,), period="5d", interval="60m").index.tz_convert(NY),
                  lambda: [dt.datetime.fromisoformat(x["t"]).astimezone(NY) for x in night.alpaca("bars", symbols="QQQ", timeframe="1Hour", feed="sip", start=today - dt.timedelta(7), end=f"{today - dt.timedelta(1)}T23:59:59Z")["bars"]["QQQ"]]):
        try:
            days |= {x.date() for x in hours()}
        except Exception as e:
            print(f"(hourly prices: {type(e).__name__})")
    return max((x for x in days if x < today), default=None)


def live(t):
    """The price of the moment from Yahoo, or else the last trade of the second source if it is under 5 minutes old."""
    try:
        price = float(night.today([t], (5,))[1][t])
        if price > 0:
            return price
    except Exception:
        pass
    try:
        x = night.alpaca("trades/latest", symbols=t.replace("-", "."), feed="iex")["trades"][t.replace("-", ".")]
        return x["p"] if now() - dt.datetime.fromisoformat(x["t"]) < dt.timedelta(minutes=5) else None
    except Exception:
        return None


def webull():
    if not (os.environ.get("WEBULL_APP_KEY") and os.environ.get("WEBULL_APP_SECRET")):
        sys.exit("WEBULL_APP_KEY and WEBULL_APP_SECRET are not set")
    return Webull(os.environ["WEBULL_APP_KEY"].strip(), os.environ["WEBULL_APP_SECRET"].strip())


def show(w):
    print(f"ACCOUNT: ${w.cash()} to spend, holds {', '.join(f'{q:f} {t} (last {p:f})' for t, (q, p) in w.held().items()) or 'nothing'}", flush=True)


def look(skip):
    w = webull()
    if not w.login():
        return print("LOGIN NEEDED: run `python orders.py login` and approve it in the Webull app")
    w.open()
    show(w)
    _, said, until, source = tonight(w, skip)
    print(said, why_not(now(), until, last_session(), source) or f"UP TO DATE: the last close is of {until}", sep="\n")
    for key, o in w.sent(now().date()).items():
        print(f"SENT {'-'.join(map(str, key))}: {o['status']}, {o['filled_quantity']} at {o['filled_price']}")


def login():
    print("LOGIN OK" if webull().login(30) else "LOGIN NOT APPROVED")


def main(skip):
    lock = TOKEN.with_name(".webull-lock").open("w")  # two runs at once would not see each other's orders in time
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        return print("NOTHING SENT by this run: another run is at work")
    w = webull()
    if not w.login(max(1, (dt.datetime.combine(now().date(), dt.time.fromisoformat(LAST), NY) - now()).total_seconds() / 60 - 1)):
        return print("NOTHING SENT: the login was not approved in the Webull app")
    w.open()
    show(w)
    plan, said, until, source = tonight(w, skip)
    print(said, flush=True)
    if stop := why_not(now(), until, last_session(), source):
        return print("NOTHING SENT:", stop)
    if not plan["orders"]:
        return print("NOTHING TO SEND")
    print("WAITING for 9:35 New York", flush=True)
    night.wait("09:35:00")
    if stop := why_not(now(), until, last_session(), source):  # the machine may have slept
        return print("NOTHING SENT:", stop)
    go(w, plan["orders"], live, now().date())
    show(w)


class _Fake:
    """Webull in miniature: a limit order that reaches the market price fills there. odd: what goes wrong, one word per order. blind: how often
    a new order cannot be shown yet, hidden: it never is, late: how often the cash is asked before the money of a sale is there."""

    def __init__(self, cash, held=None, market=None, odd=(), blind=0, hidden=False, late=0):
        self.id, self.money, self.odd, self.book, self.blind, self.hidden, self.late, self.soon = "A1", Decimal(cash), [*odd], {}, blind, hidden, late, Decimal(0)
        self.have = {t: Decimal(q) for t, q in (held or {}).items()}
        self.market = {t: Decimal(p) for t, p in (market or {}).items()}

    def bought(self, day, t, qty, price, side="BUY"):
        """An order of an earlier night"""
        self.book[f"{day}-{side}-{t}-1"] = {"client_order_id": f"{day}-{side}-{t}-1", "side": side, "symbol": t.replace("-", " "), "status": "FILLED", "filled_quantity": qty, "filled_price": price}

    def call(self, path, query=None, body=None, **head):
        what = path.split("/trading/")[1]
        if what == "assets/balances/get":
            if self.late <= 0:
                self.money, self.soon = self.money + self.soon, Decimal(0)
            self.late -= 1
            return {"account_currency_assets": [{"currency": "THB", "buying_power": "9999"}, {"currency": "USD", "buying_power": str(self.money)}]}
        if what == "assets/positions/list":
            return [{"symbol": t, "quantity": str(q), "last_price": str(self.market[t]), "instrument_type": "EQUITY"} for t, q in self.have.items() if q]
        if what in ("orders/historical-orders/list", "orders/open-orders/list"):  # one order a page
            rows = [o for o in self.book.values() if (o["status"] in ENDED) == ("historical" in what)] if self.blind <= 0 and not self.hidden else []
            k = int(query.get("pagination_key", 0))
            return {"data": [{"orders": [o]} for o in rows[k:k + 1]]} | ({"pagination_key": str(k + 1)} if k + 1 < len(rows) else {})
        oid = (query or body).get("client_order_id") or body["new_orders"][0]["client_order_id"]
        if what == "orders/get":
            if self.book and self.blind > 0:  # a new order that Webull cannot show yet, or a line that broke after sending
                self.blind -= 1
                raise Refused(417, "ORDER_NOT_READY", "") if self.blind % 2 else NoAnswer("Timeout")
            return {"orders": [self.book[oid]] if oid in self.book and not self.hidden else []}  # what the real one answers (30 Dec 2026)
        if what == "orders/cancel":
            if oid not in self.book or self.book[oid]["status"] in ENDED:
                raise Refused(417, "ORDER_CANNOT_BE_CANCELLED", "")
            self.book[oid]["status"] = "CANCELLED"
            return {}
        assert what == "orders/place" and head == {"category": "US_EQUITY"}, (what, head)
        if oid in self.book:
            raise Refused(417, "OPENAPI_ORDER_BUYING_POWER_NOT_ENOUGH" if self.hidden else "DUPLICATE_ORDER_ID", "")  # the hidden one took the money
        o, odd = body["new_orders"][0], self.odd.pop(0) if self.odd else "fills"
        t, buy, qty, limit = o["symbol"], o["side"] == "BUY", Decimal(o["quantity"]), Decimal(o["limit_price"])
        price = self.market[t]
        if odd == "gone":
            raise NoAnswer("Timeout")
        if odd == "short":
            raise Refused(417, "OPENAPI_ORDER_BUYING_POWER_NOT_ENOUGH", "")
        if odd == "refused":
            raise Refused(417, "OPENAPI_NOT_ALLOWED", "")
        if buy and qty * limit * Decimal("1.00107") > self.money or not buy and qty > self.have.get(t, 0):
            raise Refused(417, "ORDER_BUYING_POWER_NOT_ENOUGH", "")
        reached = limit >= price if buy else limit <= price
        if qty < 1 and not reached:
            raise Refused(417, "OPENAPI_FRACTION_V2_LIMIT_ORDER_QUANTITY_TOO_SMALL", "")
        done = {"half": qty / 2, "open": 0, "failed": 0}.get(odd, qty)
        if buy:
            self.money -= done * price * Decimal("1.00107")
        else:
            self.soon += done * price * Decimal("0.99893")
        self.have[t] = self.have.get(t, 0) + (done if buy else -done)
        status = {"half": "PARTIAL FILLED", "open": "SUBMITTED", "failed": "FAILED"}.get(odd, "FILLED")
        self.book[oid] = {**o, "status": status, "filled_quantity": str(done), "filled_price": str(price) if done else None}
        if odd == "lost":
            raise NoAnswer("Timeout")
        return {"client_order_id": oid}


def _self_test():
    # the signature is the one that Webull's own SDK 3.1.4 makes for the same input
    head = {"x-app-key": "key", "x-timestamp": "2026-12-30T14:35:00Z", "x-signature-version": "1.0", "x-signature-algorithm": "HMAC-SHA256", "x-signature-nonce": "nonce-1", "host": "api.webull.co.th"}
    assert signature("secret", "/trading/assets/positions/list", {**head, "account_id": "A1"}, None) == "YSQyywTtDoYIunmQzLIavYmqrTcPDzfxGpM29qgNc50="
    assert signature("secret", "/trading/orders/place", head, '{"account_id":"A1","new_orders":[{"symbol":"USD","quantity":"0.7","limit_price":"44.05"}]}') == "DEgQ8JFIWL8gpA1jBQZGONkbqdBzFxxEULp7r8mkqGI="
    assert signature("secret", "/auth/tokens/create", head, "{}") == "OZosQezXCI3bLBX7YE7xsh7QBBAcGXnz6TiTynNTkE0="

    # the line to Webull: the signed body is the one that is sent; a refusal is not the same as no answer, and no message shows the account number
    w, reply = Webull("key", "secret"), mock.Mock(status_code=200, content=b"{}", json=lambda: {"ok": 1})
    w.token = "T"
    with mock.patch.object(requests, "request", return_value=reply) as sent:
        assert w.call("/trading/orders/place", body={"a": "1"}, category="US_EQUITY") == {"ok": 1}
        (method, url), kw = sent.call_args
        head = {k: v for k, v in kw["headers"].items() if k.startswith("x-") and k not in ("x-signature", "x-version", "x-access-token")} | {"host": HOST}
        assert (method, url, kw["data"]) == ("POST", f"https://{HOST}/trading/orders/place", '{"a":"1"}') and kw["headers"]["x-signature"] == signature("secret", "/trading/orders/place", head, kw["data"])
        assert (kw["headers"]["x-access-token"], kw["headers"]["category"], kw["headers"]["x-version"]) == ("T", "US_EQUITY", "v3")
        for status, body, kind in ((417, {"error_code": "NO", "message": "why"}, Refused), (302, {}, Refused), (502, {}, NoAnswer), (429, {}, NoAnswer), (200, requests.JSONDecodeError("", "", 0), NoAnswer), (0, requests.ConnectTimeout("account_id=A1"), NoAnswer)):
            reply.status_code, reply.json = status, mock.Mock(side_effect=[body])
            sent.side_effect = body if status == 0 else None
            try:
                w.call("/x", {"account_id": "A1"})
                assert False, status
            except (Refused, NoAnswer) as e:
                assert type(e) is kind and "A1" not in str(e) and (status != 417 or str(e) == "417 NO why"), (status, e)
        assert sent.call_args.args[0] == "GET" and sent.call_args.kwargs["data"] is None
    for status, found in ((404, True), (401, False)):
        with mock.patch.object(w, "call", side_effect=Refused(status, "", "")):
            try:
                assert w.find("20261230-BUY-USD-1") is None and found
            except Refused:
                assert not found

    clock, start = [0.0], [dt.datetime(2026, 12, 30, 9, 35, tzinfo=NY)]
    fake_now = lambda: start[0] + dt.timedelta(seconds=clock[0])
    with mock.patch.object(time, "sleep", lambda s: clock.__setitem__(0, clock[0] + s)), mock.patch.object(time, "time", lambda: clock[0]), mock.patch("builtins.print") as said, mock.patch.dict(globals(), now=fake_now):
        day, every = dt.date(2026, 12, 30), math.inf
        at = lambda h, m: dt.datetime(2026, 12, 30, h, m, tzinfo=NY)
        text = lambda: " / ".join(str(c.args[0]) for c in said.call_args_list if c.args)

        def run(*todo, live=None, w=None, dollars=0, **account):
            """The orders of one night. Returns (the account afterwards, what was sent, what was said)."""
            w = w or type("Fake", (_Fake, Webull), {})(**account)
            said.reset_mock()
            clock[0] = 0.0
            go(w, [(*o, dollars) for o in todo], live or (lambda t: float(w.market[t.replace("-", " ")])), day)
            return w, [(o["side"], o["symbol"], o.get("quantity"), o.get("limit_price"), o["status"]) for o in w.book.values()], text()

        # the fund takes all the cash, with room for the fee; a second run the same night sends nothing more
        fund = ("BUY", "USD", every)
        w, sent, out = run(fund, cash="31.41", market={"USD": "44.00"})
        assert sent == [("BUY", "USD", "0.706", "44.44", "FILLED")] and [*w.book] == ["20261230-BUY-USD-1"] and 0 <= w.money < 0.5 and "NOT" not in out, sent
        assert run(fund, w=w)[1] == sent and "BOUGHT 0.706 USD at 44" in text() and "NOT" not in text()
        # a stock takes its dollars, not more on a second run, nor when its first try fills only half
        nvda = ("BUY", "NVDA", 20.0)
        w, sent, _ = run(nvda, cash="100", market={"NVDA": "190"})
        assert len(sent) == 1 and run(nvda, w=w)[1] == sent and 80 <= w.money < 81, (sent, w.money)
        w, sent, _ = run(nvda, cash="100", market={"NVDA": "190"}, odd=["half"])
        assert [x[4] for x in sent] == ["CANCELLED", "FILLED"] and 80 <= w.money < 81, (sent, w.money)
        # the first try was refused because the price had moved, the second one filled: a second run knows it (until 30 Dec 2026 it bought twice)
        w, sent, _ = run(nvda, cash="100", market={"NVDA": "191.95"}, live=lambda t: 188.5)
        assert [*w.book] == ["20261230-BUY-NVDA-2"] and run(nvda, w=w, live=lambda t: 191.95)[1] == sent and 80 <= w.money < 81, (w.book, w.money)
        # sells first, and only what is held; a part of the fund; nothing else is touched
        w, sent, out = run(("SELL", "USD", every), ("SELL", "AAPL", 1.0), ("BUY", "BRK-B", 6.6), cash="0.41", held={"USD": "0.71100", "MINE": "3"}, market={"USD": "46", "MINE": "10", "BRK B": "480", "AAPL": "250"})
        assert [x[:3] for x in sent] == [("SELL", "USD", "0.711"), ("BUY", "BRK B", "0.0135")] and w.have["MINE"] == 3 and "NOT DONE: SELL AAPL: none held" in out, (sent, out)
        part = ("SELL", "USD", 1.23456789)
        w, sent, _ = run(part, cash="0", held={"USD": "2.5"}, market={"USD": "40"}, odd=["half"])
        assert [x[2:] for x in sent] == [("1.2345", "39.60", "CANCELLED"), ("0.6173", "39.20", "FILLED")] and w.have["USD"] == Decimal("1.26545"), sent
        assert run(part, w=w)[1] == sent
        assert run(("SELL", "USD", every), cash="0", held={"USD": "0.71123"}, market={"USD": "40"})[1][0][2] == "0.71123"  # all of it, to the last decimal
        # half of it filled: the rest is taken back and tried again at a fresh price; no fill at all: three tries, then one every 5 minutes until 10:30
        w, sent, _ = run(fund, cash="100", market={"USD": "40"}, odd=["half"])
        assert [x[4] for x in sent] == ["CANCELLED", "FILLED"] and 0 <= w.money < 2 and w.have["USD"] > 2.4, (sent, w.money)
        w, sent, out = run(("SELL", "USD", every), cash="0", held={"USD": "2"}, market={"USD": "40"}, odd=["half", *["open"] * 99])
        assert [(x[2], x[3]) for x in sent[:4]] == [("2", "39.60"), ("1", "39.20"), ("1", "38.80"), ("1", "38.80")] and 8 < len(sent) < 14 and out.count("SOLD") == 1 and "NOT DONE: SELL USD" in out and f"{fake_now():%H:%M}" <= "10:32", (sent, out)
        w, sent, _ = run(("SELL", "USD", every), cash="0", held={"USD": "2"}, market={"USD": "40"}, odd=["open"] * 5)
        assert [x[4] for x in sent] == ["CANCELLED"] * 5 + ["FILLED"] and not w.have["USD"], sent  # trading was halted for a while
        # the cash is shown already but cannot be used yet
        w, sent, out = run(fund, cash="31.41", market={"USD": "44"}, odd=["short"] * 4)
        assert [x[4] for x in sent] == ["FILLED"] and clock[0] > 300 and "NOT DONE" not in out, (sent, out)
        # an order that waits does not hold up the others
        w, sent, _ = run(("SELL", "AAPL", 0.02), nvda, cash="50", held={"AAPL": "0.02"}, market={"AAPL": "250", "NVDA": "190"}, odd=["open"] * 3)
        assert [x[1] for x in sent] == ["AAPL"] * 3 + ["NVDA", "AAPL"] and sent[-1][4] == "FILLED", sent
        # the answer got lost but the order arrived: it is found again, not sent twice; it never arrived: 5 minutes later it goes out again under the same number
        w, sent, out = run(fund, cash="31.41", market={"USD": "44"}, odd=["lost"])
        assert len(sent) == 1 and w.have["USD"] == Decimal("0.7060") and "BOUGHT 0.706 USD at 44" in out and "NOT DONE" not in out, (sent, out)
        w, sent, out = run(fund, cash="31.41", market={"USD": "44"}, odd=["gone"])
        assert [*w.book] == ["20261230-BUY-USD-1"] and sent[0][4] == "FILLED" and "NOT DONE" not in out, (sent, out)
        # sent, but Webull cannot show the order for a while: it keeps looking; never at all: nobody knows, that is what it says, and there is no second order
        w, sent, out = run(fund, cash="31.41", market={"USD": "44"}, blind=6)
        assert len(sent) == 1 and "BOUGHT 0.706 USD" in out and "NOT" not in out, (sent, out)
        for trouble in ({"blind": 99999}, {"hidden": True}):
            w, sent, out = run(fund, cash="62.82", market={"USD": "44"}, odd=["half"], **trouble)
            assert len(sent) == 1 and "NOT DONE: BUY USD" in out and "look in the Webull app" in out, (trouble, sent, out)
        # the program was killed after sending: the next run takes the open order back and buys only what is missing, or finds it filled
        for state, out in (("open", ["CANCELLED", "FILLED"]), ("fills", ["FILLED"])):
            w = type("Fake", (_Fake, Webull), {})("100", market={"NVDA": "190"}, odd=[state])
            w.place("20261230-BUY-NVDA-1", "BUY", "NVDA", Decimal("0.1041"), Decimal("191.90"))
            assert [x[4] for x in run(nvda, w=w)[1]] == out and 80 <= w.money < 81, (state, w.book)
        # nobody knows about one buy yet: no other buy before that is clear, the two together could be more than the limit of a night
        w, sent, out = run(("BUY", "USD", 150.0), ("BUY", "NVDA", 100.0), cash="5000", market={"USD": "44", "NVDA": "190"}, odd=["gone"])
        assert [x[1] for x in sent] == ["USD", "NVDA"] and Decimal(5000) - w.money <= CAP and clock[0] > 300 and "NOT DONE" not in out, (sent, out)
        # the machine sleeps until the next day while the program waits: yesterday's orders are not sent any more
        with mock.patch.object(time, "sleep", lambda s: clock.__setitem__(0, clock[0] + (86400 if s == 300 else s))):
            w, sent, out = run(("SELL", "USD", every), cash="0", held={"USD": "2"}, market={"USD": "40"}, odd=["open"] * 99)
            assert len(sent) == 3 and "NOT DONE: SELL USD: too late" in out, (sent, out)
        # Webull says no: one try, and it is said why
        for odd, why in (("failed", "FAILED"), ("refused", "417 OPENAPI_NOT_ALLOWED")):
            w, sent, out = run(fund, cash="31.41", market={"USD": "44"}, odd=[odd])
            assert len(sent) == (odd == "failed") and "NOT DONE: BUY USD" in out and why in out and clock[0] < 300, (sent, out)
        # the price was old and the market is 2.5% higher: the third try reaches it; too far away for all tries: it says so
        w, sent, _ = run(fund, cash="31.41", market={"USD": "45.10"}, live=lambda t: 44.0)
        assert [x[3:] for x in sent] == [("45.32", "FILLED")] and [*w.book] == ["20261230-BUY-USD-3"], sent
        w, sent, out = run(fund, cash="31.41", market={"USD": "50"}, live=lambda t: 44.0)
        assert not sent and "NOT DONE: BUY USD" in out and "OPENAPI_FRACTION" in out, out
        # never more than the limit of a night, all buys together, also when it runs again; under $1 is not worth an order
        w, sent, out = run(("BUY", "USD", 150.0), ("BUY", "NVDA", 100.0), cash="5000", market={"USD": "44", "NVDA": "190"})
        assert Decimal("0.97") * CAP < Decimal("5000") - w.money <= CAP and len(sent) == 2, w.money
        assert run(("BUY", "USD", 150.0), ("BUY", "NVDA", 100.0), ("BUY", "AMD", 100.0), w=w)[1] == sent and f"NOT DONE: BUY AMD: ${CAP} is the limit of a night" in text(), text()
        w, sent, out = run(("SELL", "USD", every), ("BUY", "NVDA", 150.0), cash="0", held={"USD": "4"}, market={"USD": "44", "NVDA": "190"})
        assert len(sent) == 2 and 25 < w.money < 28, (sent, w.money)  # what is sold does not count
        w, sent, out = run(fund, cash="0.99", market={"USD": "44"})
        assert not sent and "NOT DONE: BUY USD: under $1 to spend" in out, out
        # the money of the sale comes later, or the price does: the next round gets it done
        w, sent, out = run(("SELL", "USD", every), nvda, cash="0", held={"USD": "2"}, market={"USD": "44", "NVDA": "190"}, late=3)
        assert [x[:2] for x in sent] == [("SELL", "USD"), ("BUY", "NVDA")] and "NOT DONE" not in out and clock[0] >= 300, (sent, out)
        w, sent, out = run(("SELL", "USD", every), nvda, cash="0", held={"USD": "2"}, market={"USD": "44", "NVDA": "190"}, late=3, dollars=20)
        assert len(sent) == 2 and "NOT DONE" not in out and clock[0] < 60, (clock, out)  # it knows how much should be there, and waits a little
        for trouble in (lambda: None, lambda: math.nan, lambda: {}["USD"]):
            prices = [trouble, trouble, lambda: 44.0]
            w, sent, out = run(fund, cash="31.41", market={"USD": "44"}, live=lambda t: (prices.pop(0) if len(prices) > 1 else prices[0])())
            assert [x[4] for x in sent] == ["FILLED"] and "NOT DONE" not in out, (sent, out)
        w, sent, out = run(fund, cash="31.41", market={"USD": "44"}, live=lambda t: None)
        assert not sent and "NOT DONE: BUY USD: no price" in out, out

        # the account as the plan sees it: its own stocks with the day they were bought, before tonight's own orders; what somebody else bought is not touched
        w = type("Fake", (_Fake, Webull), {})("10", held={"USD": "1", "BRK B": "0.5", "MINE": "3", "SOLD": "2", "MIX": "5"}, market={"USD": "44", "BRK B": "480", "MINE": "10", "SOLD": "20", "MIX": "30"})
        w.book["by hand"] = {"client_order_id": None, "side": "BUY", "symbol": "MINE", "status": "FILLED", "filled_quantity": "3", "filled_price": "9"}
        for order in (("20261222", "BRK-B", "0.2", "470"), ("20261223", "SOLD", "2", "19"), ("20261224", "SOLD", "2", "21", "SELL"), ("20261228", "MIX", "1", "29"), ("20261229", "MIX", "0.5", "31"), ("20261229", "NOFILL", "0", None)):
            w.bought(*order)
        cash, mine, others = account(w, day)
        assert (cash, mine) == (10.0, {"USD": (1.0, "20261230", 44.0), "BRK-B": (0.2, "20261222", 480.0), "MIX": (1.5, "20261228", 30.0)}) and sorted(others) == ["MINE", "SOLD"], (cash, mine, others)
        w.market["NEW"] = Decimal(25)
        run(("SELL", "BRK-B", 0.2), ("SELL", "USD", 0.4), ("BUY", "NEW", 20.0), w=w)
        again = account(w, day)
        assert again[1].keys() == mine.keys() and all(abs(again[1][t][0] - mine[t][0]) < 1e-9 and again[1][t][1:] == mine[t][1:] for t in mine) and abs(again[0] - 10) < 0.02 and sorted(again[2]) == ["MINE", "SOLD"], again

        # the whole night: the orders go out after the wait; if the machine slept past the window, or into the next day, nothing does; two runs at once: the second one stops
        import tempfile
        page = {"orders": [(*fund, 31.41)], "extra": False}
        for after, session, out in ((at(9, 35), 29, 1), (at(11, 0), 29, 0), (at(9, 35) + dt.timedelta(1), 30, 0)):
            w, sessions, asked = type("Fake", (_Fake, Webull), {"login": lambda s, m=0: asked.append(round(m)) or True, "open": lambda s: None})("31.41", market={"USD": "44"}), [29], []
            clock[0], start[0] = 0.0, at(8, 41)

            def wait(_):
                assert not w.book
                clock[0], start[0], sessions[0] = 0.0, after, session
                main([])
                assert "another run" in text()
            said.reset_mock()
            with tempfile.TemporaryDirectory() as folder, mock.patch.dict(globals(), TOKEN=pathlib.Path(folder) / "token", webull=lambda: w, tonight=lambda w, skip: (page, "the plan", dt.date(2026, 12, 29), ""), last_session=lambda: dt.date(2026, 12, sessions[0]), live=lambda t: 44.0), mock.patch.object(night, "wait", wait):
                main([])
                assert len(w.book) == out and ("NOTHING SENT" in text().split("another run")[1]) == (not out), (after, w.book, text())
                assert asked == [108], asked  # from 8:41 on the login can be approved until 10:29, a late one still gets the orders out
                look([])  # says what has been sent
                assert ("SENT 20261230-BUY-USD-1: FILLED" in text()) == bool(out) and text().index("ACCOUNT: $31.41") < text().index("the plan") < text().index("WAITING"), text()
        start[0] = at(8, 41)
        said.reset_mock()
        with tempfile.TemporaryDirectory() as folder, mock.patch.dict(globals(), TOKEN=pathlib.Path(folder) / "token", webull=lambda: w, tonight=lambda w, skip: ({"orders": []}, "the plan", dt.date(2026, 12, 29), ""), last_session=lambda: dt.date(2026, 12, 29)), mock.patch.object(night, "wait", lambda _: 1 / 0):
            main([])  # nothing to do: it does not wait
            assert "NOTHING TO SEND" in text() and "WAITING" not in text()

        # the plan gets the account, the stocks to leave out, and the prices of what is held even when it has left the list
        w = type("Fake", (_Fake, Webull), {})("10", held={"USD": "1", "OLD": "0.5", "MINE": "3"}, market={"USD": "44", "OLD": "48", "MINE": "10"})
        w.bought("20261228", "OLD", "0.5", "47")
        c, asked = night.pd.DataFrame({"USD": [44.0]}, index=[night.pd.Timestamp("2026-12-29")]), []
        plan = {"orders": [("SELL", "OLD", every, 24.0), ("SELL", "USD", 0.4, 17.6), ("BUY", "NEW", every, 50.0)]}
        with mock.patch.object(night, "dip_prices", lambda names: asked.append(names) or (c, c, "two sources agree")), mock.patch.object(night, "dip_plan", lambda *a: asked.append(a) or {**plan}), mock.patch.object(night, "report", lambda p: "R"), mock.patch.object(night, "market", lambda c: "M"):
            p, *rest = tonight(w, ["SKIP"])
            assert rest == ["M\nR\nCHECK prices: two sources agree\nNOT IN THE PLAN: MINE is held, the program will not touch it", dt.date(2026, 12, 29), "two sources agree"], rest
            assert p["orders"] == [("SELL", "OLD", 0.5, 24.0), ("SELL", "USD", 0.4, 17.6), ("BUY", "NEW", every, 50.0)], p  # its own shares, not those of somebody else
            assert "OLD" in asked[0] and "AAPL" in asked[0] and asked[1][2:] == (10.0, {"USD": (1.0, "20261230", 44.0), "OLD": (0.5, "20261228", 48.0)}, ["SKIP", "MINE"]), asked[1][2:]
            w.market["USD"] = Decimal(22)  # half of the last close: a split, or a wrong price
            assert "DISAGREE" in tonight(w, [])[3] and "USD" in tonight(w, [])[3]

        # the price of the moment: Yahoo, or the last trade of the second source if it is fresh
        clock[0], start[0] = 0.0, at(9, 40)
        trade_at = lambda hhmm, p=43.9: {"trades": {"BRK.B": {"p": p, "t": f"2026-12-30T{hhmm}:12.592188166Z"}}}
        for yahoo, second, price in ((lambda t, *a: (None, {"BRK-B": 44.0}), None, 44.0), (lambda t, *a: (None, None), trade_at("14:38"), 43.9), (lambda t, *a: {}["x"], trade_at("14:38"), 43.9), (lambda t, *a: (None, {"BRK-B": math.nan}), trade_at("14:38"), 43.9), (lambda t, *a: (None, None), trade_at("14:20"), None), (lambda t, *a: (None, None), None, None)):
            with mock.patch.object(night, "today", yahoo), mock.patch.object(night, "alpaca", lambda *a, **k: second or 1 / 0):
                assert live("BRK-B") == price, (second, price)

        # the last finished session: Yahoo's hourly prices or those of the second source, and never today
        hours = night.pd.DatetimeIndex(["2026-12-28 15:30", "2026-12-29 15:30", "2026-12-30 09:30"], tz=NY)
        good, bad = lambda *a, **k: night.pd.DataFrame({"Close": 1.0}, index=hours), lambda *a, **k: 1 / 0

        def second(path, end, **k):
            assert path == "bars" and end == "2026-12-29T23:59:59Z", end  # later than that is refused without a paid plan
            return {"bars": {"QQQ": [{"t": "2026-12-28T20:00:00Z"}, {"t": "2026-12-29T20:00:00Z"}]}}
        for yahoo, other, day_ in ((good, second, 29), (bad, second, 29), (good, bad, 29), (bad, bad, None)):
            with mock.patch.object(night, "bars", yahoo), mock.patch.object(night, "alpaca", other):
                assert last_session() == (day_ and dt.date(2026, 12, day_)), day_

        # nothing is sent too late, or with a plan that does not know yesterday's close
        assert why_not(at(8, 41), dt.date(2026, 12, 29), dt.date(2026, 12, 29)) is None
        assert "DISAGREE" in why_not(at(8, 41), dt.date(2026, 12, 29), dt.date(2026, 12, 29), "THE SOURCES DISAGREE")
        assert "late" in why_not(at(10, 31), dt.date(2026, 12, 29), dt.date(2026, 12, 29))
        assert "close" in why_not(at(8, 41), dt.date(2026, 12, 28), dt.date(2026, 12, 29))

        # the account: exactly one cash account, or it stops
        w = Webull("key", "secret")
        cash, margin = ({"account_id": i, "account_class": c} for i, c in (("A1", "INDIVIDUAL_CASH"), ("A2", "INDIVIDUAL_MRGN")))
        for accounts, ok in (([margin, cash], True), ([margin], False), ([cash, cash], False)):
            with mock.patch.object(w, "call", lambda *a, **k: accounts):
                try:
                    w.open()
                    assert ok and w.id == "A1"
                except SystemExit:
                    assert not ok

        # the login: approved in the app after a while; a login that ran out is asked for again; the next run renews the old one
        with tempfile.TemporaryDirectory() as folder, mock.patch.dict(globals(), TOKEN=pathlib.Path(folder) / "token"):
            answers, asked = [("T1", "PENDING"), ("T1", "PENDING"), ("T1", "EXPIRED"), ("T2", "PENDING"), ("T2", "NORMAL"), ("T2", "NORMAL"), ("T3", "PENDING")], []

            def call(path, query=None, body=None):
                asked.append((path.split("/")[-1], body))
                answer = answers.pop(0)
                if not answer:
                    raise Refused(401, "INVALID_TOKEN", "")
                return dict(zip(("token", "status"), answer))
            with mock.patch.object(w, "call", call):
                assert w.login(30) and w.token == "T2" and TOKEN.stat().st_mode & 0o077 == 0
                assert w.login() and asked[-1] == ("create", {"token": "T2"}) and asked[0] == ("create", {})
                assert not w.login()  # needs the app again, and nobody waits
                answers[:] = [None, ("T4", "NORMAL")]
                assert w.login() and [x[1] for x in asked[-2:]] == [{"token": "T3"}, {}]  # the key was reset: the old login is refused, a new one works
    print("self-test OK")


if __name__ == "__main__":
    do, _, skip = " ".join(sys.argv[1:]).partition("--without")
    try:
        {"": lambda: look(skip.upper().split()), "login": login, "go": lambda: main(skip.upper().split()), "--test": _self_test}[do.strip()]()
    except (Refused, NoAnswer) as e:
        sys.exit(f"STOPPED, Webull says: {e}")
