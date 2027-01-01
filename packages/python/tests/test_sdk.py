from __future__ import annotations

import json
import tempfile
import threading
import unittest
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from tracesource_scheduling import (
    JobExperimentInput,
    JobExperimentScenarioInput,
    JobPlanInput,
    MachineExperimentInput,
    MachineExperimentScenarioInput,
    MachinePlanInput,
    SuggestSetupInput,
    TraceSourceError,
    TraceSourceSchedulingClient,
    dataframe_to_csv,
    jobs_from_csv,
    machines_from_csv,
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
        self.jobs_attempts = 0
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

            if parsed.path == "/api/v1/scheduling/jobs/plans" and self.command == "POST":
                state.jobs_attempts += 1
                if state.jobs_attempts == 1:
                    reply(503, {"error": {"code": "SOLVER_BUSY", "message": "Busy"}}, {"Retry-After": "0"})
                    return
                reply(200, {
                    "data": {
                        "runId": body.get("runId") or "job_py_1",
                        "snapshotVersion": 1,
                        "status": "completed",
                        "score": {"hard": 0, "soft": -12, "feasible": True},
                        "assignments": [
                            {
                                "workOrderId": "wo-1",
                                "reference": "WO-1",
                                "technicianId": "tech-1",
                                "scheduledDate": "2027-03-01",
                                "assetId": "pump-1",
                                "priority": "p1",
                                "dueDate": "2027-03-02",
                                "onTime": True,
                            }
                        ],
                        "unscheduledWorkOrders": [
                            {
                                "workOrderId": "wo-2",
                                "reference": "WO-2",
                                "eligibleTechnicianCount": 0,
                                "deferral": {
                                    "code": "NO_ELIGIBLE_TECHNICIAN",
                                    "summary": "Missing required skill 'welding'.",
                                    "blockingFactors": ["requiredSkillHeld"],
                                    "actionableHint": "Add a certified welder.",
                                },
                            }
                        ],
                        "metrics": {
                            "solveMillis": 28,
                            "terminatedBy": "unimprovedStepCount",
                            "deterministic": True,
                            "randomSeed": 0,
                            "technicianCount": len(body["technicians"]),
                            "workOrderCount": len(body["workOrders"]),
                            "planningDayCount": len(body["window"]["dates"]),
                            "scheduledCount": 1,
                        },
                    }
                })
                return

            if parsed.path == "/api/v1/scheduling/jobs/experiments" and self.command == "POST":
                reply(200, {
                    "data": {
                        "runId": "job_exp_py_1",
                        "recommendedScenarioId": "extra_cap",
                        "paretoFrontierIds": ["base", "extra_cap"],
                        "scenarios": [
                            {
                                "id": "base",
                                "label": "Base",
                                "feasible": True,
                                "scheduledCount": 1,
                                "deferredCount": 1,
                                "p1OnTimeCount": 1,
                                "totalWorkOrders": 2,
                                "lateDaysTotal": 0,
                                "paretoOptimal": True,
                                "recommended": False,
                            },
                            {
                                "id": "extra_cap",
                                "label": "+25% Capacity",
                                "feasible": True,
                                "scheduledCount": 2,
                                "deferredCount": 0,
                                "p1OnTimeCount": 1,
                                "totalWorkOrders": 2,
                                "lateDaysTotal": 0,
                                "paretoOptimal": True,
                                "recommended": True,
                            },
                        ],
                    }
                })
                return

            if parsed.path == "/api/v1/scheduling/machines/plans" and self.command == "POST":
                reply(200, {
                    "data": {
                        "runId": "mach_py_1",
                        "status": "completed",
                        "feasible": True,
                        "hardScore": 0,
                        "mediumScore": 0,
                        "softScore": -20,
                        "tradeOffProfile": body.get("tradeOffProfile", "balanced"),
                        "deterministic": True,
                        "solveMillis": 41,
                        "assignments": [
                            {
                                "operationId": "op-1",
                                "jobId": "job-1",
                                "jobReference": "MO-1",
                                "operationName": "Mill",
                                "machineId": "cnc-1",
                                "machineName": "CNC Mill #1",
                                "operatorId": "op-a",
                                "startsAt": "2027-03-01T06:00:00Z",
                                "endsAt": "2027-03-01T07:30:00Z",
                                "setupGroup": "alu",
                                "changeoverMinutes": 0,
                                "durationMinutes": 90,
                                "sequenceIndex": 0,
                                "onTime": True,
                                "lateMinutes": 0,
                                "pinned": False,
                            }
                        ],
                        "unassigned": [],
                        "violations": [],
                        "machineSummaries": [
                            {
                                "machineId": "cnc-1",
                                "machineName": "CNC Mill #1",
                                "assignedOperationCount": 1,
                                "totalRunMinutes": 90,
                                "totalChangeoverMinutes": 0,
                                "utilizationPercent": 18.75,
                                "estimatedCost": 142.5,
                            }
                        ],
                        "metrics": {
                            "totalOperations": 1,
                            "assignedOperations": 1,
                            "unassignedOperations": 0,
                            "makespanMinutes": 90,
                            "totalChangeoverMinutes": 0,
                            "totalLateMinutes": 0,
                            "onTimeJobs": 1,
                            "totalJobs": 1,
                            "averageUtilizationPercent": 18.75,
                            "estimatedTotalCost": 142.5,
                        },
                    }
                })
                return

            if parsed.path == "/api/v1/scheduling/machines/checks" and self.command == "POST":
                reply(200, {
                    "data": {
                        "runId": "mach_chk_py_1",
                        "feasible": False,
                        "hardScore": -1,
                        "mediumScore": 0,
                        "softScore": 0,
                        "unassigned": [],
                        "violations": [
                            {
                                "code": "PRECEDENCE_VIOLATED",
                                "severity": "hard",
                                "message": "op-2 starts before predecessor op-1 finishes.",
                                "operationId": "op-2",
                                "machineId": "paint-1",
                                "impact": -1,
                            }
                        ],
                    }
                })
                return

            if parsed.path == "/api/v1/scheduling/machines/experiments" and self.command == "POST":
                reply(200, {
                    "data": {
                        "runId": "mach_exp_py_1",
                        "recommendedScenarioId": "min_changeover",
                        "paretoFrontierIds": ["balanced", "min_changeover"],
                        "scenarios": [
                            {
                                "id": "balanced",
                                "label": "Balanced",
                                "tradeOffProfile": "balanced",
                                "feasible": True,
                                "paretoOptimal": True,
                                "recommended": False,
                                "headlineDelta": "Baseline",
                            },
                            {
                                "id": "min_changeover",
                                "label": "Min Changeover",
                                "tradeOffProfile": "min_changeover",
                                "feasible": True,
                                "paretoOptimal": True,
                                "recommended": True,
                                "headlineDelta": "-25m changeover",
                            },
                        ],
                    }
                })
                return

            if parsed.path == "/api/v1/scheduling/setup/suggest" and self.command == "POST":
                if body.get("targetLanguage") == "python":
                    # Exercise rich SchedulingIntegrationKit shape from Api!
                    reply(200, {
                        "data": {
                            "recommendedMode": "hybrid",
                            "confidence": 0.91,
                            "needsAiRefinement": False,
                            "reasoning": "Matched CNC machines and certified operator co-allocation.",
                            "detectedSignals": [
                                {"category": "machines", "source": "description", "token": "cnc", "weight": 3.0},
                                {"category": "hybrid", "source": "headers", "token": "operator_skill", "weight": 3.5},
                            ],
                            "starterRules": {"mode": "hybrid", "constraints": {"enforcePrecedence": True}},
                            "starterPayload": {"window": {"startsAt": "2027-03-01T06:00:00Z", "endsAt": "2027-03-02T22:00:00Z"}},
                            "fieldMappingHints": [
                                {"sourceHeader": "machine_id", "targetField": "machines[].id", "confidence": 0.96, "mode": "machines"},
                                {"sourceHeader": "operator_skill", "targetField": "jobs[].operations[].requiredOperatorSkillIds[]", "confidence": 0.92, "mode": "hybrid"},
                            ],
                            "integrationKit": {
                                "mode": "hybrid",
                                "primaryLanguage": "python",
                                "endpointPath": "/api/v1/scheduling/machines/plans",
                                "installCommands": {"python": "pip install tracesource-scheduling"},
                                "python": "client.machines.create_plan(payload)",
                                "webhookVerifier": "verify_webhook_signature(...)",
                                "mcpConfig": '{"mcpServers":{"tracesource":{"url":"https://api.tracesource.co/mcp"}}}',
                                "recommendedMcpTools": ["scheduling_suggest_setup", "scheduling_solve_machines"],
                            },
                        }
                    })
                else:
                    reply(200, {
                        "data": {
                            "recommendedMode": "jobs",
                            "confidence": 0.89,
                            "needsAiRefinement": False,
                            "reasoning": "Matched work_order_id and technician_id headers.",
                            "detectedSignals": ["work_order_id", "technician_id"],
                            "starterRules": {"defaultDailyCapacityHours": 8.0},
                            "starterPayload": {"site": {"id": "site-1", "timeZone": "UTC"}},
                            "fieldMappingHints": [
                                {"sourceHeader": "work_order_id", "targetField": "workOrders[].id", "confidence": 0.97},
                            ],
                            "integrationKit": {
                                "mode": "jobs",
                                "language": "typescript",
                                "installCommand": "npm install @tracesource/scheduling",
                                "codeSnippet": "await client.jobs.createPlan(payload);",
                                "webhookSnippet": "verifyWebhookSignature(...)",
                                "mcpConfigSnippet": '{"mcpServers":{"tracesource":{"url":"https://api.tracesource.co/mcp"}}}',
                            },
                        }
                    })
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

    def test_jobs_from_csv_and_jobs_api_plan_and_experiment(self) -> None:
        tech_csv = (
            "id,displayName,skills,dailyCapacityHours\n"
            "tech-1,Alex Lind,hvac@2027-12-31;electrical,7.5\n"
        )
        wo_df = _DummyDataFrame(
            "id,reference,assetId,priority,durationHours,dueDate,requiredSkillIds\n"
            "wo-1,WO-1,pump-1,p1,3.5,2027-03-02,hvac\n"
            "wo-2,WO-2,pump-2,p2,,2027-03-03,welding\n"
        )
        blackouts_csv = (
            "assetId,dates,reason\n"
            "pump-1,2027-03-01,Production run\n"
            "pump-1,2027-03-03,Calibration\n"
        )

        job_input = jobs_from_csv(
            tech_csv,
            wo_df,
            blackouts_csv,
            site_id="plant-north",
            time_zone="Europe/Stockholm",
            window_starts_at="2027-03-01T00:00:00Z",
            window_ends_at="2027-03-04T00:00:00Z",
        )
        self.assertIsInstance(job_input, JobPlanInput)
        payload = job_input.to_api_dict()
        self.assertEqual(payload["window"]["dates"], ["2027-03-01", "2027-03-02", "2027-03-03"])
        self.assertEqual(payload["technicians"][0]["dailyCapacityHours"], 7.5)
        self.assertEqual(payload["technicians"][0]["skills"][0]["id"], "hvac")
        self.assertEqual(payload["technicians"][0]["skills"][0]["validUntil"], "2027-12-31")
        self.assertEqual(payload["workOrders"][1]["durationHours"], 2.0)
        self.assertTrue(payload["workOrders"][1]["durationAssumed"])
        self.assertEqual(payload["assetBlackouts"][0]["dates"], ["2027-03-01", "2027-03-03"])

        client = TraceSourceSchedulingClient("ts_live_key", base_url=self.base_url)
        plan = client.jobs.create_plan(job_input)
        self.assertEqual(plan.status, "completed")
        self.assertEqual(plan.assignments[0].technician_id, "tech-1")
        self.assertEqual(plan["assignments"][0]["workOrderId"], "wo-1")
        self.assertIsNotNone(plan.unscheduled_work_orders[0].deferral)
        self.assertEqual(plan.unscheduled_work_orders[0].deferral.code, "NO_ELIGIBLE_TECHNICIAN")

        plan_reqs = [r for r in self.state.requests if r["path"] == "/api/v1/scheduling/jobs/plans"]
        self.assertEqual(len(plan_reqs), 2)
        self.assertTrue(plan_reqs[0]["headers"]["idempotency-key"])
        self.assertEqual(plan_reqs[0]["headers"]["idempotency-key"], plan_reqs[1]["headers"]["idempotency-key"])

        exp = client.jobs.run_experiment(
            JobExperimentInput(
                base_request=job_input,
                scenarios=[
                    JobExperimentScenarioInput(id="base", label="Base"),
                    JobExperimentScenarioInput(id="extra_cap", label="+25% Capacity", capacity_multiplier=1.25),
                ],
            ),
            idempotency_key="job-exp-py-1",
        )
        self.assertEqual(exp.recommended_scenario_id, "extra_cap")
        self.assertEqual(exp.pareto_frontier_ids, ["base", "extra_cap"])
        exp_req = [r for r in self.state.requests if r["path"] == "/api/v1/scheduling/jobs/experiments"][0]
        self.assertEqual(exp_req["headers"]["idempotency-key"], "job-exp-py-1")
        self.assertEqual(exp_req["body"]["scenarios"][1]["capacityMultiplier"], 1.25)

    def test_machines_from_csv_and_machines_api_plan_check_experiment(self) -> None:
        machines_csv = (
            "id,name,capabilities,hourlyCost,operatingFrom,operatingUntil,blackoutStart,blackoutEnd,blackoutReason\n"
            "cnc-1,CNC Mill #1,milling;drilling,95.0,2027-03-01T06:00:00Z,2027-03-01T22:00:00Z,,,\n"
            "paint-1,Powder Coat #1,coating,80.0,2027-03-01T06:00:00Z,2027-03-01T22:00:00Z,2027-03-01T12:00:00Z,2027-03-01T13:00:00Z,Nozzle purge\n"
        )
        operations_df = _DummyDataFrame(
            "id,jobId,jobReference,name,requiredCapability,durationMinutes,setupGroup,predecessorOperationIds,requiredOperatorSkillIds,priority,dueAt\n"
            "op-1,job-1,MO-1,Mill Housing,milling,90,alu,,cnc-cert,p1,2027-03-01T18:00:00Z\n"
            "op-2,job-1,MO-1,Coat Housing,coating,45,matte-black,op-1,coat-cert,p1,2027-03-01T18:00:00Z\n"
        )
        changeovers_csv = (
            "machineId,fromSetupGroup,toSetupGroup,minutes\n"
            "cnc-1,alu,steel,35\n"
        )
        operators_csv = (
            "id,name,skillIds,availableFrom,availableUntil\n"
            "op-a,Samira Patel,cnc-cert,2027-03-01T06:00:00Z,2027-03-01T14:00:00Z\n"
        )

        with tempfile.TemporaryDirectory() as tmp:
            co_path = Path(tmp) / "changeovers.csv"
            co_path.write_text(changeovers_csv, encoding="utf-8")
            machine_input = machines_from_csv(
                machines_csv,
                operations_df,
                co_path,
                operators_csv,
                time_zone="Europe/Stockholm",
                window_starts_at="2027-03-01T06:00:00Z",
                window_ends_at="2027-03-02T22:00:00Z",
                default_changeover_minutes=15,
            )

        self.assertIsInstance(machine_input, MachinePlanInput)
        payload = machine_input.to_api_dict()
        self.assertEqual(len(payload["machines"]), 2)
        self.assertEqual(len(payload["jobs"]), 1)
        self.assertEqual(len(payload["jobs"][0]["operations"]), 2)
        self.assertEqual(payload["jobs"][0]["operations"][1]["predecessorOperationIds"], ["op-1"])
        self.assertEqual(payload["changeoverRules"][0]["fromSetupGroup"], "alu")
        self.assertEqual(payload["changeoverRules"][0]["minutes"], 35)
        self.assertEqual(payload["operators"][0]["skillIds"], ["cnc-cert"])
        self.assertEqual(payload["machines"][1]["blackouts"][0]["reason"], "Nozzle purge")

        client = TraceSourceSchedulingClient("ts_live_key", base_url=self.base_url)
        plan = client.machines.create_plan(machine_input)
        self.assertTrue(plan.feasible)
        self.assertEqual(plan.assignments[0].machine_id, "cnc-1")
        self.assertEqual(plan.metrics.makespan_minutes, 90)
        plan_req = [r for r in self.state.requests if r["path"] == "/api/v1/scheduling/machines/plans"][0]
        self.assertTrue(plan_req["headers"]["idempotency-key"])

        check = client.machines.check(machine_input)
        self.assertFalse(check.feasible)
        self.assertEqual(check.violations[0].code, "PRECEDENCE_VIOLATED")
        check_req = [r for r in self.state.requests if r["path"] == "/api/v1/scheduling/machines/checks"][0]
        self.assertNotIn("idempotency-key", check_req["headers"])

        exp = client.machines.run_experiment(
            MachineExperimentInput(
                base_request=machine_input,
                scenarios=[
                    MachineExperimentScenarioInput(id="balanced", label="Balanced", trade_off_profile="balanced"),
                    MachineExperimentScenarioInput(
                        id="min_changeover",
                        label="Min Changeover",
                        trade_off_profile="min_changeover",
                        changeover_multiplier=0.5,
                    ),
                ],
            )
        )
        self.assertEqual(exp.recommended_scenario_id, "min_changeover")
        self.assertEqual(exp.pareto_frontier_ids, ["balanced", "min_changeover"])
        exp_req = [r for r in self.state.requests if r["path"] == "/api/v1/scheduling/machines/experiments"][0]
        self.assertTrue(exp_req["headers"]["idempotency-key"])
        self.assertEqual(exp_req["body"]["scenarios"][1]["changeoverMultiplier"], 0.5)

    def test_setup_suggest_supports_both_compact_and_rich_integration_kit(self) -> None:
        client = TraceSourceSchedulingClient("ts_live_key", base_url=self.base_url)

        # 1. Keyword args + rich SchedulingIntegrationKit response normalization
        rich = client.setup.suggest(
            description="Schedule CNC machines with certified operators",
            sample_headers=["machine_id", "operator_skill"],
            target_language="python",
            time_zone="Europe/Stockholm",
        )
        self.assertEqual(rich.recommended_mode, "hybrid")
        self.assertEqual(rich["recommendedMode"], "hybrid")
        self.assertFalse(rich.needs_ai_refinement)
        self.assertEqual(rich.integration_kit.language, "python")
        self.assertEqual(rich.integration_kit.install_command, "pip install tracesource-scheduling")
        self.assertEqual(rich.integration_kit.code_snippet, "client.machines.create_plan(payload)")
        self.assertEqual(rich.integration_kit.webhook_snippet, "verify_webhook_signature(...)")
        self.assertIn("/mcp", rich.integration_kit.mcp_config_snippet)

        # 2. Typed SuggestSetupInput + compact integrationKit shape
        compact = client.setup.suggest(
            SuggestSetupInput(
                description="Dispatch HVAC technicians to daily work orders",
                sample_headers=["work_order_id", "technician_id"],
                target_language="typescript",
            )
        )
        self.assertEqual(compact.recommended_mode, "jobs")
        self.assertEqual(compact.field_mapping_hints[0].target_field, "workOrders[].id")
        self.assertEqual(compact.integration_kit.install_command, "npm install @tracesource/scheduling")

    def test_csv_helpers_validate_required_fields_and_infer_capability(self) -> None:
        with self.assertRaises(ValueError):
            jobs_from_csv("id,name\n", "id,durationHours\nwo-1,2\n")
        with self.assertRaises(ValueError):
            machines_from_csv("id,name,capabilities\ncnc-1,CNC,\n", "id,requiredCapability,durationMinutes\nop-1,milling,30\n")

        inferred = machines_from_csv(
            "id,name,capabilities\ncnc-1,CNC,milling\n",
            "id,allowedMachineIds,durationMinutes\nop-1,cnc-1,45\n",
        )
        self.assertEqual(inferred.jobs[0].operations[0].required_capability, "milling")


if __name__ == "__main__":
    unittest.main()
