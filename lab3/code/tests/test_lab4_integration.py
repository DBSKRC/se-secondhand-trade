import contextlib
import http.client
import http.cookiejar
import json
import threading
import urllib.error
import urllib.request

import pytest

from campus import mobile, mobile_api, storage


@pytest.fixture
def server(tmp_path):
    database = storage.Database(tmp_path / "integration.sqlite3")
    database.initialize()
    with mobile.LocalServer(("127.0.0.1", 0), mobile_api.Api(database)) as host:
        thread = threading.Thread(target=host.serve_forever, daemon=True)
        thread.start()
        try:
            yield host
        finally:
            host.shutdown()
            thread.join()


class Client:
    def __init__(self, server):
        self.url = f"http://127.0.0.1:{server.server_port}"
        self.opener = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))

    def call(self, action, data=None):
        request = urllib.request.Request(
            self.url + "/api/" + action,
            None if data is None else json.dumps(data).encode(),
            {"Content-Type": "application/json", "Origin": self.url})
        with self.opener.open(request, timeout=10) as response:
            return json.load(response)


def test_http_trade_report_and_audit(server):
    admin, seller, buyer = [Client(server) for _ in range(3)]
    for client, name, action in (
        (admin, "admin", "setup"), (seller, "seller", "register"),
        (buyer, "buyer", "register"),
    ):
        fields = {"account": name, "password": "test-password"}
        client.call(action, fields)
        client.call("login", fields)
    item = seller.call("create", {
        "title": "算法导论", "description": "无缺页", "price": "29.50",
        "category": "books", "condition": "like-new", "key": "publish-1",
    })["id"]
    seller.call("submit", {"id": item})
    admin.call("review", {"id": item, "decision": "approve", "reason": "通过"})
    view = buyer.call("item", {"id": item})
    assert buyer.call("search", {"keyword": "' OR 1=1 --"})["total"] == 0
    reservation = buyer.call("reserve", {
        "id": item, "price_cents": 2950, "version": view["version"],
        "key": "reserve-1",
    })["id"]
    for client, action in ((seller, "accept"), (seller, "deliver"),
                           (buyer, "complete")):
        client.call("trade", {"id": reservation, "action": action})
    record = buyer.call("records", {"side": "buy"})[0]
    assert (record["state"], record["item_state"], record["price_cents"]) == (
        "completed", "completed", 2950)
    report = buyer.call("report", {
        "id": item, "reason": "核对商品描述", "key": "report-1"})["id"]
    with pytest.raises(urllib.error.HTTPError) as denied:
        buyer.call("resolve", {"id": report, "result": "不应允许"})
    assert denied.value.code == 409
    admin.call("resolve", {"id": report, "result": "已核对并回复"})
    reports = admin.call("reports", {})
    assert reports[0]["handled_at"] is not None
    summary = admin.call("stats", {"scope": "admin"})
    assert (summary["completed"], summary["valid_reservations"],
            summary["reports_handled"]) == (1, 0, 1)
    logs = admin.call("audit", {"entity": "reservation", "outcome": "ok"})
    assert {row["action"] for row in logs} >= {
        "reserve", "accept", "deliver", "complete"}
    assert admin.call("audit", {"actor": "' OR 1=1 --"}) == []
    with server.api.database.connection() as connection:
        stored = connection.execute(
            "SELECT state, price_cents FROM reservations WHERE id = ?",
            (reservation,)).fetchone()
    assert tuple(stored) == ("completed", 2950)


def test_deep_json_returns_400_then_server_recovers(server):
    payload = b'{"x":' + b'[' * 4096 + b'0' + b']' * 4096 + b'}'
    with contextlib.closing(http.client.HTTPConnection(
            "127.0.0.1", server.server_port, timeout=5)) as connection:
        connection.request("POST", "/api/register", payload, {
            "Content-Type": "application/json",
            "Origin": f"http://127.0.0.1:{server.server_port}",
        })
        response = connection.getresponse()
        assert response.status == 400
        assert "error" in json.loads(response.read())
    assert Client(server).call("session")["needs_admin"]
