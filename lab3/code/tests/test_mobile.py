"""Verify the mobile API over real local HTTP requests."""

import http.cookiejar
import json
import pathlib
import tempfile
import threading
import unittest
import urllib.error
import urllib.request

from campus import mobile
from campus import mobile_api
from campus import domain
from campus import storage


class Client:
    """Model one browser with a cookie jar."""

    def __init__(self, url):
        self.url = url
        self.opener = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()),
        )

    def action(self, name, fields=None, origin=None):
        """Perform a same-origin request and decode JSON."""
        data = None if fields is None else json.dumps(fields).encode()
        request = urllib.request.Request(
            self.url + "/api/" + name,
            data,
            {"Content-Type": "application/json", "Origin": origin or self.url},
        )
        with self.opener.open(request, timeout=10) as response:
            return json.load(response)


class MobileTest(unittest.TestCase):
    """Run a fresh HTTP server against a temporary database."""

    def setUp(self):
        # unittest closes registered contexts even when setup fails.
        # pylint: disable-next=consider-using-with
        directory = self.enterContext(tempfile.TemporaryDirectory())
        database = storage.Database(pathlib.Path(directory) / "mobile.db")
        database.initialize()
        api = mobile_api.Api(database)
        self.api = api
        self.database = database
        with self.assertRaisesRegex(domain.RuleError, "未知操作"):
            api.call(None, "not-an-action", {})
        server = self.enterContext(mobile.LocalServer(("127.0.0.1", 0), api))
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(server.shutdown)
        self.url = f"http://127.0.0.1:{server.server_port}"

    def test_transaction_with_separate_sessions(self):
        """Check the buyer, seller and admin maintain separate identities."""
        password = "test-password"
        moderator, seller, buyer = (Client(self.url) for _ in range(3))
        for client, account, action in (
            (moderator, "mod", "setup"),
            (seller, "seller", "register"),
            (buyer, "buyer", "register"),
        ):
            fields = {"account": account, "password": password}
            client.action(action, fields)
            client.action("login", fields)
            identity = client.action("session")["user"]
            self.assertEqual(account, identity["account"])
        payload = {
            "title": "数学教材", "description": "无缺页", "price": "29.50",
            "category": "books", "condition": "good", "key": "submit-once",
        }
        item = seller.action("create", payload)["id"]
        seller.action("submit", {"id": item})
        with self.assertRaises(urllib.error.HTTPError) as denied:
            buyer.action("review", {"id": item, "decision": "approve"})
        self.assertEqual(409, denied.exception.code)
        review_cursor = seller.action("notifications", {})["cursor"]
        moderator.action("review", {
            "id": item, "decision": "approve", "reason": "图片和描述已核对",
        })
        review_events = seller.action(
            "notifications", {"after": review_cursor})["events"]
        self.assertEqual(["商品审核通过"],
                         [event["title"] for event in review_events])
        self.assertEqual(f"edit/{item}", review_events[0]["route"])
        view = buyer.action("item", {"id": item})
        seller_cursor = seller.action("notifications", {})["cursor"]
        buyer_cursor = buyer.action("notifications", {})["cursor"]
        booking = buyer.action("reserve", {
            "id": item, "price_cents": 2950, "version": view["version"],
            "key": "reserve-once",
        })["id"]
        incoming = seller.action("notifications", {"after": seller_cursor})
        self.assertEqual(["收到新的商品预约"],
                         [event["title"] for event in incoming["events"]])
        self.assertEqual("trades/sell", incoming["events"][0]["route"])
        self.assertEqual([], buyer.action(
            "notifications", {"after": buyer_cursor})["events"])
        seller.action("trade", {"id": booking, "action": "accept"})
        seller.action("trade", {"id": booking, "action": "deliver"})
        buyer.action("trade", {"id": booking, "action": "complete"})
        record = buyer.action("records", {"side": "buy"})[0]
        self.assertEqual(("completed", "completed", 2950),
                         (record["state"], record["item_state"],
                          record["price_cents"]))
        incoming = buyer.action("notifications", {"after": buyer_cursor})
        self.assertEqual(2, len(incoming["events"]))
        self.assertTrue(all(event["route"] == "trades/buy"
                            for event in incoming["events"]))
        self.assertEqual([], buyer.action(
            "notifications", {"after": incoming["cursor"]})["events"])
        buyer.action("logout", {})
        with self.assertRaises(urllib.error.HTTPError):
            buyer.action("notifications", {"after": 0})
        self.assertIsNone(buyer.action("session")["user"])

    def test_notification_backlog_is_private_and_paginated(self):
        """A disconnected receiver catches up without gaps or duplicate IDs."""
        accounts = self.api.services.accounts
        seller_id = accounts.register("owner", "test-password")
        admin_id = accounts.bootstrap_admin("moderator", "test-password")
        accounts.register("outsider", "test-password")
        seller = accounts.login("owner", "test-password")
        outsider = accounts.login("outsider", "test-password")
        item = self.api.create(seller, {
            "title": "通知测试教材", "description": "无缺页", "price": "20",
            "category": "books", "condition": "good", "key": "test-item",
        })["id"]
        cursor = self.api.notifications(seller, {})["cursor"]
        with self.database.write() as connection:
            for _ in range(55):
                self.database.audit(
                    connection, admin_id, "review", "item", item,
                    "review", "published", "测试通知分页",
                )
        first = self.api.notifications(seller, {"after": cursor})
        second = self.api.notifications(seller, {"after": first["cursor"]})
        events = first["events"] + second["events"]
        self.assertEqual((50, 5), (len(first["events"]),
                                   len(second["events"])))
        self.assertEqual(55, len({event["id"] for event in events}))
        self.assertEqual([], self.api.notifications(
            seller, {"after": second["cursor"]})["events"])
        self.assertEqual([], self.api.notifications(
            outsider, {"after": cursor})["events"])
        self.assertEqual(seller_id, self.api.session(seller)["user"]["id"])
        for invalid in (-2, True, "0"):
            with self.assertRaises(domain.RuleError):
                self.api.notifications(seller, {"after": invalid})

    def test_local_origin_and_static_ui(self):
        """Reject cross-origin writes and serve the app entry point."""
        client = Client(self.url)
        with self.assertRaises(urllib.error.HTTPError) as denied:
            client.action("setup", {}, "https://elsewhere.invalid")
        self.assertEqual(403, denied.exception.code)
        with client.opener.open(self.url, timeout=10) as response:
            self.assertIn("校园拾光".encode(), response.read())
        self.assertTrue(client.action("session")["needs_admin"])

    def test_expired_session_can_log_in_again(self):
        """Distinguish expired credentials so the UI can recover its login."""
        client = Client(self.url)
        credentials = {"account": "member", "password": "test-password"}
        client.action("register", credentials)
        client.action("login", credentials)
        with self.database.write() as connection:
            connection.execute("UPDATE sessions SET expires_at = 0")
        with self.assertRaises(urllib.error.HTTPError) as expired:
            client.action("records", {"side": "buy"})
        self.assertEqual(401, expired.exception.code)
        self.assertIsNone(client.action("session")["user"])
        client.action("login", credentials)
        self.assertEqual([], client.action("records", {"side": "buy"}))

    def test_audit_filters_and_pagination(self):
        """Expose older logs and combined filters through the HTTP API."""
        client = Client(self.url)
        credentials = {"account": "moderator", "password": "test-password"}
        client.action("setup", credentials)
        client.action("login", credentials)
        actor = client.action("session")["user"]["id"]
        with self.database.write() as connection:
            for entity in ("item", "reservation"):
                for index in range(55):
                    self.database.audit(
                        connection, actor, "review", entity, index + 1,
                        "review", "published",
                    )
        filters = {"actor": "moderator", "action": "review",
                   "entity": "item", "outcome": "ok", "limit": 20}
        pages = [client.action("audit", {**filters, "offset": offset})
                 for offset in (0, 20, 40)]
        self.assertEqual([20, 20, 15], list(map(len, pages)))
        rows = [row for page in pages for row in page]
        self.assertEqual(55, len({row["id"] for row in rows}))
        self.assertTrue(all(row["entity"] == "item" for row in rows))
        self.assertTrue(all(row["before_state"] == "review" for row in rows))
        self.assertTrue(all(row["after_state"] == "published" for row in rows))
        with self.assertRaises(urllib.error.HTTPError):
            client.action("audit", {**filters, "offset": -1})


if __name__ == "__main__":
    unittest.main()
