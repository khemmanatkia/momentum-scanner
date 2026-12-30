"""Sends the nightly plan (night.py dip) to Webull Thailand by itself.

    python orders.py                     # look only: the account and tonight's orders; nothing is sent
    python orders.py login               # waits up to 30 minutes for the user to approve the login in the Webull app
    python orders.py go                  # REAL MONEY: at 9:35 New York it sends tonight's orders, each once, and waits for the fills
    python orders.py --test              # self-check (no internet)

Not investment advice.
"""
import base64
import datetime as dt
import hashlib
import hmac
import json
import os
import pathlib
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
CAP = Decimal(200)  # dollars: the most that one night may spend
ROOM = "0.01", "0.02", "0.03"  # each order gets up to 3 tries: how far beyond the live price it may fill
FEE = Decimal("1.0011")  # 0.10% + 7% VAT
LAST = "10:30"  # New York; the later after the open, the less the plan made in the ten-year test
ENDED = "FILLED", "CANCELLED", "FAILED"


class Refused(Exception):
    """Webull said no, so nothing happened."""

    def __init__(self, status, code, text):
        super().__init__(f"{status} {code} {text}".strip())
        self.status, self.code = status, code


class NoAnswer(Exception):
    """Nobody knows whether it happened."""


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
        return {p["symbol"].replace(" ", "-"): (Decimal(p["quantity"]), Decimal(p["last_price"])) for p in rows if p["instrument_type"] == "EQUITY"}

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


def orders(plan, held, cash):
    """[(side, ticker, dollars to spend or None for all that is held)], sells first. Only what the plan names, and only what is held is sold."""
    sell = [*plan["sell"], *[night.FUND] * (plan["fund"] == "SELL")]
    pot = cash + sum(held[t][0] * held[t][1] for t in {*sell, *plan["hold"], night.FUND} & held.keys())
    return [("SELL", t, None) for t in sell] + [("BUY", night.FUND, CAP)] * (plan["fund"] == "BUY") + [("BUY", t, min(pot / 5, CAP)) for t in plan["buy"]]


def number(day, side, t, n):
    """Every try has its own fixed number, so a second run of the same night finds it and does not send it again."""
    return f"{day:%Y%m%d}-{side}-{t}-{n}"


def trade(w, side, t, dollars, live, day):
    """One order of the plan, each try at a fresh price. Returns the tries as they ended."""
    tries = []
    for n, room in enumerate(map(Decimal, ROOM), 1):
        oid = number(day, side, t, n)
        if not w.find(oid):
            time.sleep(5)  # Webull may need a moment to free the money or the shares of the order before
            if side == "SELL":
                left = w.held().get(t, (Decimal(0),))[0]
            else:
                left = min(dollars - sum(q * p for q, p in map(filled, tries)) * FEE, w.cash())
            if left <= 0 or side == "BUY" and left < 2:
                break
            price = live(t)
            if not (price and price > 0):
                raise NoAnswer("no price now: the market is closed, or Yahoo is late")
            if side == "SELL":
                limit, shares = (Decimal(str(price)) * (1 - room)).quantize(Decimal("0.01"), ROUND_DOWN), left
            else:
                limit = (Decimal(str(price)) * (1 + room)).quantize(Decimal("0.01"), ROUND_UP)
                shares = (left / (FEE * limit)).quantize(Decimal("0.0001"), ROUND_DOWN)
            try:
                w.place(oid, side, t, shares, limit)
            except Refused as e:
                if "QUANTITY_TOO_SMALL" in e.code and n < len(ROOM):  # under 1 share the limit has to reach the market: the price has moved on
                    continue
                raise
            except NoAnswer:
                pass  # settle() finds out whether it arrived
        tries.append(w.settle(oid))
        if tries[-1]["status"] != "CANCELLED":
            break
    return tries


def go(w, plan, live, day):
    for side, t, dollars in orders(plan, w.held(), w.cash()):
        try:
            tries = trade(w, side, t, dollars, live, day)
        except (Refused, NoAnswer) as e:
            print(f"{'NOT DONE' if isinstance(e, Refused) else 'NOT CONFIRMED'}: {side} {t}: {e}", flush=True)
            continue
        for o in tries:
            if filled(o)[0]:
                print(f"{'BOUGHT' if side == 'BUY' else 'SOLD'} {o['filled_quantity']} {t} at {o['filled_price']}, commission {o.get('commission')}, fees {o.get('fees')}, {o.get('filled_time_at')}", flush=True)
        if not tries or tries[-1]["status"] != "FILLED":
            print(f"NOT DONE: {side} {t}: {f'the last try ended as { {k: v for k, v in tries[-1].items() if "account" not in k} }' if tries else 'none held' if side == 'SELL' else 'under $2 to spend'}", flush=True)


def now():
    return dt.datetime.now(NY)


def why_not(t, closes_until, last_session):
    if f"{t:%H:%M}" > LAST:
        return f"too late, it is after {LAST} in New York"
    if closes_until != last_session:
        return f"the last close of the plan is {closes_until}, but the market was open on {last_session}"


def tonight():
    """(the plan, the day of the last close it knows)"""
    c, v = night.dip_prices(night.listed(700))
    return night.dip_plan(c, v), c.index[-1].date()


def last_session():
    """The last finished trading day, from Yahoo's hourly prices: they are there even when the daily row is late."""
    days = {x.date() for x in night.bars(["QQQ"], period="5d", interval="60m").index.tz_convert(NY)}
    return max(x for x in days if x < now().date())


def live(t):
    prices = night.today([t])[1]
    return None if prices is None else prices[t]


def webull():
    if not (os.environ.get("WEBULL_APP_KEY") and os.environ.get("WEBULL_APP_SECRET")):
        sys.exit("WEBULL_APP_KEY and WEBULL_APP_SECRET are not set")
    return Webull(os.environ["WEBULL_APP_KEY"].strip(), os.environ["WEBULL_APP_SECRET"].strip())


def show(w):
    held, cash = w.held(), w.cash()
    print(f"ACCOUNT: ${cash} to spend, holds {', '.join(f'{q:f} {t} (last {p:f})' for t, (q, p) in held.items()) or 'nothing'}", flush=True)
    return held, cash


def look():
    w, (plan, until) = webull(), tonight()
    print(f"PLAN after the close of {until}: { {k: x for k, x in plan.items() if k != 'why'} }. {why_not(now(), until, last_session()) or 'Up to date'}")
    if not w.login():
        return print("LOGIN NEEDED: run `python orders.py login` and approve it in the Webull app")
    w.open()
    held, cash = show(w)
    todo, keep = orders(plan, held, cash), {*plan["hold"], *[night.FUND] * (plan["fund"] == "HOLD")}
    for side, t, dollars in todo:
        sent = w.find(number(now().date(), side, t, 1))
        print(f"SENT {side} {t}: {sent['status']}" if sent else f"WOULD {side} {t}: {f'up to ${min(dollars, cash):.2f}' if side == 'BUY' else held[t][0] if t in held else 'NOT HELD'}")
    for t in keep - held.keys():
        print(f"MISSING: the plan holds {t}, the account does not")
    for t in held.keys() - keep - {t for _, t, _ in todo}:
        print(f"NOT IN THE PLAN: {t} is held, the program will not touch it")


def login():
    print("LOGIN OK" if webull().login(30) else "LOGIN NOT APPROVED")


def main():
    w, (plan, until) = webull(), tonight()
    if stop := why_not(now(), until, last_session()):
        return print("NOTHING SENT:", stop)
    if not w.login(max(1, (dt.datetime.combine(now().date(), dt.time(9, 34), NY) - now()).total_seconds() / 60)):
        return print("NOTHING SENT: the login was not approved in the Webull app")
    w.open()
    print(f"WAITING for 9:35 New York with {orders(plan, *show(w)) or 'no orders'}", flush=True)
    night.wait("09:35:00")
    if stop := why_not(now(), until, last_session()):  # the machine may have slept
        return print("NOTHING SENT:", stop)
    go(w, plan, live, now().date())
    show(w)


class _Fake:
    """Webull in miniature: a limit order that reaches the market price fills there. odd: what goes wrong, one word per order."""

    def __init__(self, cash, held=None, market=None, odd=(), blind=0):
        self.id, self.money, self.odd, self.book, self.blind = "A1", Decimal(cash), [*odd], {}, blind
        self.have = {t: Decimal(q) for t, q in (held or {}).items()}
        self.market = {t: Decimal(p) for t, p in (market or {}).items()}

    def call(self, path, query=None, body=None, **head):
        what = path.split("/trading/")[1]
        if what == "assets/balances/get":
            return {"account_currency_assets": [{"currency": "THB", "buying_power": "9999"}, {"currency": "USD", "buying_power": str(self.money)}]}
        if what == "assets/positions/list":
            return [{"symbol": t, "quantity": str(q), "last_price": str(self.market[t]), "instrument_type": "EQUITY"} for t, q in self.have.items() if q]
        oid = (query or body).get("client_order_id") or body["new_orders"][0]["client_order_id"]
        if what == "orders/get":
            if self.book and self.blind:  # a new order that Webull cannot show yet, or a line that broke after sending
                self.blind -= 1
                raise Refused(417, "ORDER_NOT_READY", "") if self.blind % 2 else NoAnswer("Timeout")
            return {"orders": [self.book[oid]] if oid in self.book else []}  # what the real one answers (30 Dec 2026)
        if what == "orders/cancel":
            if oid not in self.book or self.book[oid]["status"] in ENDED:
                raise Refused(417, "ORDER_CANNOT_BE_CANCELLED", "")
            self.book[oid]["status"] = "CANCELLED"
            return {}
        assert what == "orders/place" and head == {"category": "US_EQUITY"} and oid not in self.book, (what, head, oid)
        o, odd = body["new_orders"][0], self.odd.pop(0) if self.odd else "fills"
        t, buy, qty, limit = o["symbol"], o["side"] == "BUY", Decimal(o["quantity"]), Decimal(o["limit_price"])
        price = self.market[t]
        if odd == "gone":
            raise NoAnswer("Timeout")
        if buy and qty * limit * Decimal("1.00107") > self.money or not buy and qty > self.have.get(t, 0):
            raise Refused(417, "ORDER_BUYING_POWER_NOT_ENOUGH", "")
        reached = limit >= price if buy else limit <= price
        if qty < 1 and not reached:
            raise Refused(417, "OPENAPI_FRACTION_V2_LIMIT_ORDER_QUANTITY_TOO_SMALL", "")
        done = {"half": qty / 2, "open": 0, "failed": 0}.get(odd, qty)
        self.money += done * price * (Decimal("-1.00107") if buy else Decimal("0.99893"))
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

    clock = [0.0]
    with mock.patch.object(time, "sleep", lambda s: clock.__setitem__(0, clock[0] + s)), mock.patch.object(time, "time", lambda: clock[0]), mock.patch("builtins.print") as said:
        day = dt.date(2026, 12, 30)
        at = lambda h, m: dt.datetime(2026, 12, 30, h, m, tzinfo=NY)
        plan = lambda **k: {"fund": "NOTHING", "sell": [], "buy": [], "hold": [], **k}

        def run(plan, live=None, w=None, **account):
            """One night. Returns (the account afterwards, what was sent, what was said)."""
            w = w or type("Fake", (_Fake, Webull), {})(**account)
            said.reset_mock()
            go(w, plan, live or (lambda t: float(w.market[t])), day)
            return w, [(o["side"], o["symbol"], o["quantity"], o["limit_price"], o["status"]) for o in w.book.values()], " / ".join(str(c.args[0]) for c in said.call_args_list if c.args)

        # the fund takes all the cash, with room for the fee; a second run the same night sends nothing more
        w, sent, _ = run(plan(fund="BUY"), cash="31.41", market={"USD": "44.00"})
        assert sent == [("BUY", "USD", "0.706", "44.44", "FILLED")] and [*w.book] == ["20261230-BUY-USD-1"] and 0 <= w.money < 0.5, sent
        assert run(plan(fund="BUY"), w=w)[1] == sent
        # a stock takes a fifth of the pot, not more on a second run, nor when its first try fills only half
        w, sent, _ = run(plan(buy=["NVDA"]), cash="100", market={"NVDA": "190"})
        assert len(sent) == 1 and run(plan(buy=["NVDA"]), w=w)[1] == sent and 80 <= w.money < 81, (sent, w.money)
        w, sent, _ = run(plan(buy=["NVDA"]), cash="100", market={"NVDA": "190"}, odd=["half"])
        assert [x[4] for x in sent] == ["CANCELLED", "FILLED"] and 80 <= w.money < 81, (sent, w.money)
        # sells first, and only what is held; the stock takes a fifth of the pot out of what the sale brought; nothing else is touched
        w, sent, text = run(plan(fund="SELL", sell=["AAPL"], buy=["BRK-B"]), cash="0.41", held={"USD": "0.71100", "MINE": "3"}, market={"USD": "46", "MINE": "10", "BRK B": "480"}, live=lambda t: {"USD": 46.0, "BRK-B": 480.0}[t])
        assert [x[:3] for x in sent] == [("SELL", "USD", "0.711"), ("BUY", "BRK B", "0.0136")] and w.have["MINE"] == 3 and "AAPL" in text, (sent, text)
        # half of it filled: the rest is taken back and tried again at a fresh price; no fill at all: three tries, then it stops
        w, sent, _ = run(plan(fund="BUY"), cash="100", market={"USD": "40"}, odd=["half"])
        assert [x[4] for x in sent] == ["CANCELLED", "FILLED"] and 0 <= w.money < 2 and w.have["USD"] > 2.4, (sent, w.money)
        w, sent, text = run(plan(fund="SELL"), cash="0", held={"USD": "2"}, market={"USD": "40"}, odd=["half", "open", "open"])
        assert [(x[2], x[3], x[4]) for x in sent] == [("2", "39.60", "CANCELLED"), ("1", "39.20", "CANCELLED"), ("1", "38.80", "CANCELLED")] and "NOT DONE" in text, (sent, text)
        # the answer got lost but the order arrived: it is found again, not sent twice; it never arrived: not sent again either, and the next order goes ahead
        w, sent, text = run(plan(fund="BUY"), cash="31.41", market={"USD": "44"}, odd=["lost"])
        assert len(sent) == 1 and w.have["USD"] == Decimal("0.7060") and "BOUGHT 0.706 USD at 44" in text and "NOT DONE" not in text, (sent, text)
        w, sent, text = run(plan(sell=["AAPL"], buy=["NVDA"]), cash="50", held={"AAPL": "0.02"}, market={"AAPL": "250", "NVDA": "190"}, odd=["gone"])
        assert [x[:2] for x in sent] == [("BUY", "NVDA")] and "NOT CONFIRMED: SELL AAPL" in text, (sent, text)
        # sent, but Webull cannot show the order for a while: it keeps looking; never at all: nobody knows, and that is what it says
        w, sent, text = run(plan(fund="BUY"), cash="31.41", market={"USD": "44"}, blind=6)
        assert len(sent) == 1 and "BOUGHT 0.706 USD" in text and "NOT" not in text, (sent, text)
        w, sent, text = run(plan(fund="BUY"), cash="31.41", market={"USD": "44"}, blind=9999)
        assert len(sent) == 1 and "NOT CONFIRMED: BUY USD: order 20261230-BUY-USD-1" in text, (sent, text)
        # Webull says no: one try, and it is said why
        w, sent, text = run(plan(fund="BUY"), cash="31.41", market={"USD": "44"}, odd=["failed"])
        assert [x[4] for x in sent] == ["FAILED"] and "NOT DONE: BUY USD" in text, (sent, text)
        # the price was old and the market is 2.5% higher: the third try reaches it
        w, sent, _ = run(plan(fund="BUY"), cash="31.41", market={"USD": "45.10"}, live=lambda t: 44.0)
        assert [x[3:] for x in sent] == [("45.32", "FILLED")] and [*w.book] == ["20261230-BUY-USD-3"], sent
        # too far away for all three tries: it says so
        w, sent, text = run(plan(fund="BUY"), cash="31.41", market={"USD": "50"}, live=lambda t: 44.0)
        assert not sent and "NOT DONE: BUY USD: 417 OPENAPI_FRACTION" in text, text
        # never more than the cap; under $2 is not worth an order; no price, no order
        w, sent, _ = run(plan(fund="BUY"), cash="5000", market={"USD": "44"})
        assert Decimal("0.97") * CAP < Decimal("5000") - w.money <= CAP, w.money
        assert not run(plan(fund="BUY"), cash="1.99", market={"USD": "44"})[1]
        w, sent, text = run(plan(fund="BUY"), cash="31.41", market={"USD": "44"}, live=lambda t: None)
        assert not sent and "NOT CONFIRMED: BUY USD: no price" in text, text
        assert run(plan(fund="HOLD", hold=["AAPL"]), cash="31", held={"USD": "1", "AAPL": "1"}, market={"USD": "44", "AAPL": "250"})[1] == []

        # the whole night: the orders go out after the wait; if the machine slept past the window, or into the next day, nothing does
        for after, session, out in ((at(9, 35), 29, 1), (at(11, 0), 29, 0), (at(9, 35) + dt.timedelta(1), 30, 0)):
            w, clocks, sessions = type("Fake", (_Fake, Webull), {"login": lambda s, m=0: True, "open": lambda s: None})("31.41", market={"USD": "44"}), [at(8, 41)], [29]

            def wait(_):
                assert not w.book
                clocks[0], sessions[0] = after, session
            said.reset_mock()
            with mock.patch.dict(globals(), webull=lambda: w, tonight=lambda: (plan(fund="BUY"), dt.date(2026, 12, 29)), now=lambda: clocks[0], last_session=lambda: dt.date(2026, 12, sessions[0]), live=lambda t: 44.0), mock.patch.object(night, "wait", wait):
                main()
                assert len(w.book) == out, (after, w.book)
                look()  # says what has been sent instead of what it would send
                assert ("SENT BUY USD: FILLED" if out else "WOULD BUY USD") in " / ".join(str(c.args[0]) for c in said.call_args_list), said.call_args_list

        # the look names what the plan holds and the account does not, and the other way round
        w = type("Fake", (_Fake, Webull), {"login": lambda s, m=0: True, "open": lambda s: None})("5", held={"USD": "1", "AAPL": "1"}, market={"USD": "44", "AAPL": "250"})
        said.reset_mock()
        with mock.patch.dict(globals(), webull=lambda: w, tonight=lambda: (plan(fund="SELL", hold=["NVDA"]), dt.date(2026, 12, 29)), now=lambda: at(8, 41), last_session=lambda: dt.date(2026, 12, 29)):
            look()
        text = " / ".join(str(c.args[0]) for c in said.call_args_list)
        assert "WOULD SELL USD: 1" in text and "MISSING: the plan holds NVDA" in text and "NOT IN THE PLAN: AAPL" in text and "PLAN: USD" not in text and not w.book, text

        # nothing is sent too late, or with a plan that does not know yesterday's close
        assert why_not(at(8, 41), dt.date(2026, 12, 29), dt.date(2026, 12, 29)) is None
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
        import tempfile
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
    {"": look, "login": login, "go": main, "--test": _self_test}[" ".join(sys.argv[1:])]()
