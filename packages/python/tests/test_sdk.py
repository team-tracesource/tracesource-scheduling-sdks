from __future__ import annotations

import json
import tempfile
import threading
import unittest
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from tracesource_scheduling import (
    TraceSourceError,
    TraceSourceSchedulingClient,
    dataframe_to_csv,
    records_to_csv,
    sign_webhook_payload,
    verify_webhook_signature,
)


class _DummyDataFrame:
    def __init__(self, csv_text: str) -> None:
        self._csv_text = csv_text

    def to_csv(self, index: bool = True) -> str:
        return self._csv_text


class _MockState:
    def __init__(self) -> None:
        self.requests: list[dict] = []
        self.roster_attempts = 0
        self.exp_polls = 0


def _make_handler(state: _MockState):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args) -> None:  # noqa: A002
            return

        def _handle(self) -> None:
            length = int(self.headers.get("Content-Length") or "0")
            raw = self.rfile.read(length).decode("utf-8") if length > 0 else ""
            body = json.loads(raw) if raw else None
            parsed = urllib.parse.urlparse(self.path)
            qs = urllib.parse.parse_qs(parsed.query)
            state.requests.append({
                "method": self.command,
                "path": parsed.path,
                "query": qs,
                "headers": {k.lower(): v for k, v in self.headers.items()},
                "body": body,
            })

            def reply(status: int, payload: dict | None, extra_headers: dict[str, str] | None = None) -> None:
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("X-Request-Id", "req_py_123")
                for k, v in (extra_headers or {}).items():
                    self.send_header(k, v)
                self.end_headers()
                if payload is not None:
                    self.wfile.write(json.dumps(payload).encode("utf-8"))

            if parsed.path == "/api/v1/scheduling/rosters" and self.command == "POST":
                state.roster_attempts += 1
                if state.roster_attempts == 1:
                    reply(429, {"error": {"code": "RATE_LIMIT", "message": "Slow down"}}, {"Retry-After": "0"})
                    return
                reply(202, {"data": {"rosterId": "ros_py_1", "customerId": qs["customerId"][0], "status": "queued"}})
                return

            if parsed.path == "/api/v1/scheduling/rosters/ros_py_1" and self.command == "GET":
                reply(200, {"data": {"rosterId": "ros_py_1", "status": "completed", "score": {"hard": 0, "soft": -80, "feasible": True}}})
                return

            if parsed.path == "/api/v1/workspaces/ws_1/scheduling/datasets" and self.command == "POST":
                reply(201, {
                    "data": {
                        "valid": True,
                        "employeeCount": 2,
                        "shiftCount": 1,
                        "totalHeadCount": 1,
                        "absenceCount": 0,
                        "contractBands": {"70%": 1, "100%": 1},
                        "issues": [],
                        "dataset": {"id": "ds_py_1", "name": body["name"]},
                    }
                })
                return

            if parsed.path == "/api/v1/workspaces/ws_1/scheduling/experiments" and self.command == "POST":
                reply(202, {"data": {"id": "exp_py_1", "name": body["name"], "status": "queued", "scenarioCount": len(body["scenarios"])}})
                return

            if parsed.path == "/api/v1/workspaces/ws_1/scheduling/experiments/exp_py_1" and self.command == "GET":
                state.exp_polls += 1
                done = state.exp_polls >= 2
                reply(200, {
                    "data": {
                        "id": "exp_py_1",
                        "status": "completed" if done else "running",
                        "paretoFrontierIds": ["balanced", "fairer"] if done else [],
                        "recommendedScenarioId": "fairer" if done else None,
                    }
                })
                return

            if parsed.path == "/api/v1/developer/customers/missing":
                reply(404, {"error": {"code": "NOT_FOUND", "message": "Missing customer"}})
                return

            reply(200, {"data": {}})

        do_GET = _handle
        do_POST = _handle
        do_PUT = _handle
        do_DELETE = _handle

    return Handler


class TraceSourcePythonSdkTests(unittest.TestCase):
    def setUp(self) -> None:
        self.state = _MockState()
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), _make_handler(self.state))
        self.port = self.server.server_address[1]
        self.base_url = f"http://127.0.0.1:{self.port}"
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()

    def test_rosters_retry_preserves_idempotency_key_and_polls(self) -> None:
        client = TraceSourceSchedulingClient("ts_test_key", base_url=self.base_url)
        created = client.rosters.create("hotel-12", {"siteId": "site-1", "staff": [], "shifts": []})
        self.assertEqual(created["rosterId"], "ros_py_1")
        self.assertEqual(created["customerId"], "hotel-12")

        posts = [r for r in self.state.requests if r["path"] == "/api/v1/scheduling/rosters"]
        self.assertEqual(len(posts), 2)
        self.assertEqual(posts[0]["headers"]["authorization"], "Bearer ts_test_key")
        self.assertTrue(posts[0]["headers"]["idempotency-key"])
        self.assertEqual(posts[0]["headers"]["idempotency-key"], posts[1]["headers"]["idempotency-key"])

        done = client.rosters.wait_for_completion("hotel-12", "ros_py_1", interval_seconds=0.01)
        self.assertEqual(done["status"], "completed")

    def test_records_csv_files_dataframes_and_experiment_polling(self) -> None:
        client = TraceSourceSchedulingClient("jwt_ws", base_url=self.base_url)
        imported = client.lab.import_records(
            "ws_1",
            name="Ward 4",
            site_id="site-icu",
            time_zone="Europe/Stockholm",
            window_starts_at="2027-03-01T00:00:00Z",
            window_ends_at="2027-03-08T00:00:00Z",
            employees=[
                {"id": "e1", "name": "Anna", "roles": ["nurse", "lead"], "contractPercent": "70%", "tags": ["senior", "mentor"]},
                {"id": "e2", "name": "Bo", "roles": ["nurse"], "contractPercent": "100%", "onCall": False},
            ],
            shifts=[
                {"id": "s1", "roleId": "nurse", "startsAt": "2027-03-01T06:00:00Z", "endsAt": "2027-03-01T14:00:00Z"},
            ],
        )
        self.assertEqual(imported["dataset"]["id"], "ds_py_1")
        last_body = self.state.requests[-1]["body"]
        self.assertIn("nurse;lead", last_body["employeesCsv"])
        self.assertIn("senior;mentor", last_body["employeesCsv"])
        self.assertIn("false", last_body["employeesCsv"])

        # Duck-typed DataFrame helper
        df = _DummyDataFrame("id,name,roles\ne1,Anna,nurse\n")
        self.assertEqual(dataframe_to_csv(df), "id,name,roles\ne1,Anna,nurse\n")

        # File loader helper
        with tempfile.TemporaryDirectory() as tmp:
            emp_csv = Path(tmp) / "employees.csv"
            shf_csv = Path(tmp) / "shifts.csv"
            emp_csv.write_text("id,name,roles\ne1,Anna,nurse\n", encoding="utf-8")
            shf_csv.write_text("id,roleId,startsAt,endsAt\ns1,nurse,2027-03-01T06:00:00Z,2027-03-01T14:00:00Z\n", encoding="utf-8")
            from_files = client.lab.import_csv_files(
                "ws_1", name="From Files", site_id="site-icu", time_zone="Europe/Stockholm",
                window_starts_at="2027-03-01T00:00:00Z", window_ends_at="2027-03-08T00:00:00Z",
                employees_path=emp_csv, shifts_path=shf_csv,
            )
            self.assertEqual(from_files["dataset"]["id"], "ds_py_1")

        # Experiment run + polling
        exp = client.lab.start_experiment("ws_1", {
            "name": "ICU Trade-Off",
            "datasetId": "ds_py_1",
            "scenarios": [
                {"id": "balanced", "label": "Balanced", "tradeOffProfile": "balanced"},
                {"id": "fairer", "label": "Fairer", "tradeOffProfile": "fairer", "resilienceShockCount": 1},
            ],
        })
        self.assertEqual(exp["status"], "queued")
        done = client.lab.wait_for_experiment("ws_1", exp["id"], interval_seconds=0.01)
        self.assertEqual(done["status"], "completed")
        self.assertEqual(done["recommendedScenarioId"], "fairer")

    def test_structured_error_mapping(self) -> None:
        client = TraceSourceSchedulingClient("ts_test_key", base_url=self.base_url)
        with self.assertRaises(TraceSourceError) as ctx:
            client.customers.delete("missing")
        self.assertEqual(ctx.exception.status, 404)
        self.assertEqual(ctx.exception.code, "NOT_FOUND")
        self.assertEqual(ctx.exception.request_id, "req_py_123")

    def test_webhook_hmac_verification_and_records_to_csv(self) -> None:
        secret = "whsec_py_secret"
        payload = '{"event":"roster.completed","rosterId":"ros_py_1"}'
        ts = 1798680000
        sig = sign_webhook_payload("del_99", ts, payload, secret)

        delivery_id, verified_ts = verify_webhook_signature(
            payload=payload,
            secret=secret,
            headers={
                "Webhook-Id": "del_99",
                "Webhook-Timestamp": str(ts),
                "Webhook-Signature": f"v1,oldSig {sig}",
            },
            now_seconds=ts + 10,
        )
        self.assertEqual((delivery_id, verified_ts), ("del_99", ts))

        with self.assertRaises(ValueError):
            verify_webhook_signature(
                payload=payload + "!",
                secret=secret,
                headers={"webhook-id": "del_99", "webhook-timestamp": str(ts), "webhook-signature": sig},
                now_seconds=ts + 10,
            )

        with self.assertRaises(ValueError):
            verify_webhook_signature(
                payload=payload,
                secret=secret,
                headers={"webhook-id": "del_99", "webhook-timestamp": str(ts - 900), "webhook-signature": sig},
                now_seconds=ts,
            )

        self.assertEqual(records_to_csv([]), "")


if __name__ == "__main__":
    unittest.main()
