"""The web API and the live connector."""

import json
import time

import httpx
from fastapi.testclient import TestClient

from aegis import store
from aegis.connectors.otel_demo import OtelDemo
from aegis.server import app

client = TestClient(app)


def wait_for(incident_id: str, *statuses: str, headers: dict | None = None) -> dict:
    for _ in range(100):
        body = client.get(f"/api/incidents/{incident_id}", headers=headers).json()
        if body["status"] in statuses:
            return body
        time.sleep(0.05)
    raise AssertionError(f"incident stuck in {body['status']}")


def test_config_lists_models_scenarios_and_voices():
    body = client.get("/api/config").json()
    assert body["source"] == "simulator" and len(body["scenarios"]) == 3
    assert {v["id"] for v in body["voices"]} == {"aria", "butler"} and body["models"][0]["id"] == "offline"


def test_full_incident_over_http_and_the_live_feed():
    incident_id = client.post("/api/incidents/trigger", json={"scenario": "payment-failure"}).json()["id"]
    waiting = wait_for(incident_id, "awaiting_decision")
    done = client.post(
        f"/api/incidents/{incident_id}/decision",
        json={"decision": "go", "plan_hash": waiting["gate"]["plan_hash"], "by": "tester"},
    )
    assert done.status_code == 200
    assert wait_for(incident_id, "resolved")["result"]["outcome"] == "resolved"
    assert client.post(f"/api/incidents/{incident_id}/decision", json={"decision": "go", "plan_hash": "x"}).status_code == 409

    feed = client.get(f"/api/incidents/{incident_id}/stream").text
    assert feed.count("event: step") == len(store.INCIDENTS[incident_id].events) and '"status": "resolved"' in feed
    resumed = client.get(f"/api/incidents/{incident_id}/stream", headers={"last-event-id": "3"}).text
    assert resumed.count("event: step") == len(store.INCIDENTS[incident_id].events) - 4
    odd = client.get(f"/api/incidents/{incident_id}/stream", headers={"last-event-id": "not-a-number"})
    assert odd.status_code == 200 and odd.text.count("event: step") == len(store.INCIDENTS[incident_id].events)


def test_webhook_accepts_alertmanager_shape_and_ignores_repeats():
    alert = {
        "alerts": [
            {
                "status": "firing",
                "labels": {"alertname": "HighErrors", "service_name": "cart", "severity": "high"},
                "annotations": {"summary": "cart is failing"},
            }
        ]
    }
    first = client.post("/api/alerts", json=alert).json()["ids"]
    again = client.post("/api/alerts", json=alert).json()["ids"]
    assert len(first) == 1 and (again == first or store.INCIDENTS[first[0]].status not in store.OPEN)
    assert store.INCIDENTS[first[0]].alert["service"] == "cart"
    # nothing is known about "cart" in the simulator, so the agents must hand over instead of guessing
    assert wait_for(first[0], "escalated")["gate"] is None


def test_a_malformed_webhook_is_ignored_not_a_crash():
    for body in (
        {"alerts": "not a list"},
        {"alerts": ["text", 7, None]},
        {"alerts": [{"labels": "x", "annotations": 3, "status": "resolved"}]},
    ):
        reply = client.post("/api/alerts", json=body)
        assert reply.status_code == 200 and reply.json() == {"ids": []}
    assert client.get("/api/incidents").json() == []


def test_the_security_policy_lets_the_screen_draw_its_own_background():
    policy = client.get("/api/config").headers["Content-Security-Policy"]
    assert "img-src 'self' data:" in policy and "script-src" not in policy  # pictures only, scripts still come from this site


def test_bad_requests_are_rejected():
    assert client.post("/api/incidents/trigger", json={"scenario": "nope"}).status_code == 404
    assert client.post("/api/incidents/trigger", json={"scenario": "payment-failure", "model": "azure"}).status_code == 400
    assert client.get("/api/incidents/unknown").status_code == 404
    assert client.post("/api/alerts", content="x" * 70_000, headers={"content-type": "application/json"}).status_code == 413


def test_api_token_protects_everything_that_changes_state(monkeypatch):
    monkeypatch.setenv("AEGIS_API_TOKEN", "s3cret-for-this-test")
    assert client.post("/api/incidents/trigger", json={"scenario": "payment-failure"}).status_code == 401
    assert client.post("/api/security/drill").status_code == 401
    ok = client.post("/api/security/drill", headers={"Authorization": "Bearer s3cret-for-this-test"})
    assert ok.status_code == 200 and all(r["held"] for r in ok.json())


def test_api_token_protects_the_reads_and_the_live_feed(monkeypatch):
    monkeypatch.setenv("AEGIS_API_TOKEN", "s3cret-for-this-test")
    auth = {"Authorization": "Bearer s3cret-for-this-test"}
    incident_id = client.post("/api/incidents/trigger", json={"scenario": "payment-failure"}, headers=auth).json()["id"]
    reads = ["/api/incidents", f"/api/incidents/{incident_id}", "/api/security/report", "/api/security/audit"]
    feed = f"/api/incidents/{incident_id}/stream"
    for path in [*reads, feed]:
        assert client.get(path).status_code == 401, path
        assert client.get(path, headers={"Authorization": "Bearer wrong"}).status_code == 401, path
    assert all(client.get(path, headers=auth).status_code == 200 for path in reads)
    assert client.get("/api/config").status_code == 200  # the health check stays open

    # finish the incident so its feed ends, then read the feed the way EventSource does: cookie, no header
    gate = wait_for(incident_id, "awaiting_decision", headers=auth)["gate"]
    go = {"decision": "go", "plan_hash": gate["plan_hash"]}
    assert client.post(f"/api/incidents/{incident_id}/decision", json=go, headers=auth).status_code == 200
    wait_for(incident_id, "resolved", headers=auth)
    browser = TestClient(app, cookies={"aegis_token": "s3cret-for-this-test"})
    assert browser.get(feed).status_code == 200 and "event: step" in browser.get(feed).text
    assert browser.get(f"/api/incidents/{incident_id}").status_code == 401  # the cookie only opens the feed
    assert TestClient(app, cookies={"aegis_token": "wrong"}).get(feed).status_code == 401


def test_security_headers_are_set():
    headers = client.get("/api/config").headers
    assert headers["x-frame-options"] == "DENY" and "default-src 'self'" in headers["content-security-policy"]


# --- the live connector, against recorded-shape Prometheus answers and a real flag file ---
def prometheus(request: httpx.Request) -> httpx.Response:
    query = request.url.params["query"]
    if "sum by (service_name)" in query:
        result = [
            {"metric": {"service_name": "payment"}, "value": [0, "0.48"]},
            {"metric": {"service_name": "cart"}, "value": [0, "0.01"]},
            {"metric": {"service_name": "idle"}, "value": [0, "NaN"]},
        ]
    elif "histogram_quantile" in query:
        result = [{"metric": {}, "value": [0, "2100.5"]}]
    else:
        assert 'service_name="payment"' in query
        result = [{"metric": {}, "value": [0, "0.48"]}]
    return httpx.Response(200, json={"status": "success", "data": {"result": result}})


def test_live_connector_reads_metrics_flags_and_switches_a_flag_off(tmp_path, monkeypatch):
    flags = tmp_path / "demo.flagd.json"
    flags.write_text(
        json.dumps(
            {
                "flags": {
                    "paymentFailure": {"defaultVariant": "50%", "variants": {"50%": 0.5, "off": 0}},
                    "cartFailure": {"defaultVariant": "off", "variants": {"on": True, "off": False}},
                }
            }
        )
    )
    monkeypatch.setenv("OTEL_DEMO_FLAG_FILE", str(flags))
    demo = OtelDemo(httpx.Client(transport=httpx.MockTransport(prometheus)))

    assert demo.signals("payment")["metrics"] == {"error_rate": 0.48, "p95_ms": 2100.5, "requests_per_min": 0.48}
    assert demo.detect() == [
        {
            "name": "HighErrorRate",
            "service": "payment",
            "severity": "critical",
            "summary": "payment is failing 48% of its requests.",
        }
    ]
    assert [c["target"] for c in demo.changes("payment")] == ["paymentFailure"]

    assert demo.apply("set_feature_flag", "paymentFailure", "off") == "flag paymentFailure is now off"
    assert json.loads(flags.read_text())["flags"]["paymentFailure"]["defaultVariant"] == "off"
    assert demo.changes("payment") == []
    for bad in (("set_feature_flag", "paymentFailure", "banana"), ("restart_service", "payment", "")):
        try:
            demo.apply(*bad)
            raise AssertionError("should have refused")
        except RuntimeError:
            pass


def test_no_data_from_the_live_system_never_reads_as_healthy(monkeypatch, tmp_path):
    from aegis.agents.verifier import healthy

    empty = httpx.MockTransport(lambda _r: httpx.Response(200, json={"status": "success", "data": {"result": []}}))
    metrics = OtelDemo(httpx.Client(transport=empty)).signals("payment")["metrics"]
    assert metrics == {}
    assert not healthy(metrics)


def test_the_watcher_opens_an_incident_by_itself_and_does_not_repeat_it(monkeypatch, tmp_path):
    from aegis import server

    flags = tmp_path / "demo.flagd.json"
    flags.write_text(json.dumps({"flags": {"paymentFailure": {"defaultVariant": "50%", "variants": {"50%": 0.5, "off": 0}}}}))
    monkeypatch.setenv("OTEL_DEMO_FLAG_FILE", str(flags))
    monkeypatch.setenv("AEGIS_SOURCE", "otel-demo")
    demo = OtelDemo(httpx.Client(transport=httpx.MockTransport(prometheus)))
    monkeypatch.setattr(server, "get_connector", lambda: demo)
    monkeypatch.setattr("aegis.connectors.get_connector", lambda: demo)

    first = server.watch_once(quiet=180)
    assert len(first) == 1
    wait_for(first[0], "awaiting_decision")
    assert server.watch_once(quiet=180) == []  # still open: the same alert does not open a second room

    store.INCIDENTS[first[0]].status = "rejected"  # a human said no-go
    assert server.watch_once(quiet=180) == []  # ...so it stays quiet for a while
    again = server.watch_once(quiet=0)
    assert len(again) == 1 and again != first  # and speaks up again once the quiet time is over
    wait_for(again[0], "awaiting_decision")


def test_watching_is_off_in_the_simulator_and_on_when_asked_in_live_mode(monkeypatch):
    from aegis import server

    monkeypatch.setenv("AEGIS_WATCH_EVERY", "20")
    assert server.watch_every() == 0  # the simulator has nothing to watch
    monkeypatch.setenv("AEGIS_SOURCE", "otel-demo")
    get_connector_cache_clear()
    assert server.watch_every() == 20


def get_connector_cache_clear():
    from aegis.connectors import get_connector

    get_connector.cache_clear()


def test_scanning_a_live_system_that_is_down_explains_itself(monkeypatch):
    from aegis import server

    class Down:
        name = "otel-demo"

        def detect(self):
            raise httpx.ConnectError("connection refused")

    monkeypatch.setattr(server, "get_connector", lambda: Down())
    reply = client.post("/api/incidents/scan-live", json={})
    assert reply.status_code == 502 and "demo shop running" in reply.json()["detail"]
