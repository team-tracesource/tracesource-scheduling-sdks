import { describe, it, before, after } from "node:test";
import assert from "node:assert/strict";
import http from "node:http";
import {
  TraceSourceSchedulingClient,
  TraceSourceError,
  signWebhookPayload,
  verifyWebhookSignature,
} from "../dist/index.js";

describe("@tracesource/scheduling TypeScript SDK", () => {
  let server;
  let baseUrl;
  const requests = [];
  let retryCounter = 0;
  let expPolls = 0;

  before(async () => {
    server = http.createServer(async (req, res) => {
      const chunks = [];
      for await (const c of req) chunks.push(c);
      const rawBody = Buffer.concat(chunks).toString("utf8");
      const body = rawBody ? JSON.parse(rawBody) : null;
      requests.push({
        method: req.method,
        url: req.url,
        headers: req.headers,
        body,
      });

      const parsed = new URL(req.url, "http://127.0.0.1");
      res.setHeader("Content-Type", "application/json");
      res.setHeader("X-Request-Id", "req_mock_123");

      // Simulate one transient 503 on roster creation to test automatic retry
      if (parsed.pathname === "/api/v1/scheduling/rosters" && req.method === "POST") {
        retryCounter++;
        if (retryCounter === 1) {
          res.statusCode = 503;
          res.setHeader("Retry-After", "0");
          res.end(JSON.stringify({ error: { code: "SOLVER_BUSY", message: "Try again" } }));
          return;
        }
        res.statusCode = 202;
        res.end(
          JSON.stringify({
            data: {
              rosterId: "ros_1",
              customerId: parsed.searchParams.get("customerId"),
              siteId: body.siteId,
              timeZone: body.timeZone,
              startsAt: body.startsAt,
              endsAt: body.endsAt,
              status: "queued",
            },
          }),
        );
        return;
      }

      if (parsed.pathname === "/api/v1/scheduling/rosters/ros_1" && req.method === "GET") {
        res.statusCode = 200;
        res.end(
          JSON.stringify({
            data: {
              rosterId: "ros_1",
              customerId: parsed.searchParams.get("customerId"),
              siteId: "hotel-stockholm",
              timeZone: "Europe/Stockholm",
              startsAt: "2027-03-01T00:00:00Z",
              endsAt: "2027-03-08T00:00:00Z",
              status: "completed",
              score: { hard: 0, soft: -120, feasible: true },
            },
          }),
        );
        return;
      }

      if (parsed.pathname === "/api/v1/workspaces/ws_1/scheduling/datasets" && req.method === "POST") {
        res.statusCode = body.dryRun ? 200 : 201;
        res.end(
          JSON.stringify({
            data: {
              valid: true,
              employeeCount: 2,
              shiftCount: 1,
              totalHeadCount: 1,
              absenceCount: 0,
              roles: ["nurse"],
              tags: ["senior"],
              contractBands: { "70%": 1, "100%": 1 },
              issues: [],
              dataset: body.dryRun
                ? null
                : {
                    id: "ds_1",
                    name: body.name,
                    source: "csv",
                    siteId: body.siteId,
                    timeZone: body.timeZone,
                    windowStartsAt: body.windowStartsAt,
                    windowEndsAt: body.windowEndsAt,
                    employeeCount: 2,
                    shiftCount: 1,
                    totalHeadCount: 1,
                    absenceCount: 0,
                    roles: ["nurse"],
                    tags: ["senior"],
                    createdAt: "2027-03-01T00:00:00Z",
                    updatedAt: "2027-03-01T00:00:00Z",
                  },
            },
          }),
        );
        return;
      }

      if (parsed.pathname === "/api/v1/workspaces/ws_1/scheduling/experiments" && req.method === "POST") {
        res.statusCode = 202;
        res.end(
          JSON.stringify({
            data: {
              id: "exp_1",
              name: body.name,
              status: "queued",
              datasetId: body.datasetId,
              scenarioCount: body.scenarios.length,
              paretoFrontierIds: [],
              totalSolveMillis: 0,
              createdAt: "2027-03-01T00:00:00Z",
              updatedAt: "2027-03-01T00:00:00Z",
            },
          }),
        );
        return;
      }

      if (parsed.pathname === "/api/v1/workspaces/ws_1/scheduling/experiments/exp_1" && req.method === "GET") {
        expPolls++;
        res.statusCode = 200;
        res.end(
          JSON.stringify({
            data: {
              id: "exp_1",
              name: "Ward Trade-Off",
              status: expPolls >= 2 ? "completed" : "running",
              datasetId: "ds_1",
              scenarioCount: 2,
              paretoFrontierIds: expPolls >= 2 ? ["balanced", "fairer"] : [],
              recommendedScenarioId: expPolls >= 2 ? "fairer" : null,
              totalSolveMillis: expPolls >= 2 ? 310 : 0,
              createdAt: "2027-03-01T00:00:00Z",
              updatedAt: "2027-03-01T00:00:00Z",
            },
          }),
        );
        return;
      }

      if (parsed.pathname === "/api/v1/developer/customers/missing") {
        res.statusCode = 404;
        res.end(JSON.stringify({ error: { code: "NOT_FOUND", message: "Customer not found" } }));
        return;
      }

      res.statusCode = 200;
      res.end(JSON.stringify({ data: {} }));
    });

    await new Promise((resolve) => server.listen(0, "127.0.0.1", resolve));
    const addr = server.address();
    baseUrl = `http://127.0.0.1:${addr.port}`;
  });

  after(async () => {
    await new Promise((resolve) => server.close(resolve));
  });

  it("retries transient 503 preserving Idempotency-Key and passes customerId query param", async () => {
    const client = new TraceSourceSchedulingClient({ apiKey: "ts_test_key", baseUrl });
    const created = await client.rosters.create("hotel-12", {
      siteId: "hotel-stockholm",
      timeZone: "Europe/Stockholm",
      startsAt: "2027-03-01T00:00:00Z",
      endsAt: "2027-03-08T00:00:00Z",
      staff: [{ staffId: "e1", name: "Anna", roleIds: ["desk"], contractHoursPerWeek: 32 }],
      shifts: [{ shiftId: "s1", roleId: "desk", startsAt: "2027-03-01T06:00:00Z", endsAt: "2027-03-01T14:00:00Z" }],
    });

    assert.equal(created.rosterId, "ros_1");
    assert.equal(created.customerId, "hotel-12");
    const postReqs = requests.filter((r) => r.url.startsWith("/api/v1/scheduling/rosters?"));
    assert.equal(postReqs.length, 2);
    assert.equal(postReqs[0].headers["authorization"], "Bearer ts_test_key");
    assert.ok(postReqs[0].headers["idempotency-key"]);
    // Same Idempotency-Key MUST be preserved across retries!
    assert.equal(postReqs[0].headers["idempotency-key"], postReqs[1].headers["idempotency-key"]);

    const done = await client.rosters.waitForCompletion("hotel-12", "ros_1", { intervalMs: 10 });
    assert.equal(done.status, "completed");
    assert.equal(done.score?.feasible, true);
  });

  it("validates/imports CSV datasets and polls What-If Experiments until Pareto completion", async () => {
    const client = new TraceSourceSchedulingClient({ apiKey: "jwt_workspace", baseUrl });
    const dryRun = await client.lab.validateDataset("ws_1", {
      name: "Ward 4",
      siteId: "site-icu",
      timeZone: "Europe/Stockholm",
      windowStartsAt: "2027-03-01T00:00:00Z",
      windowEndsAt: "2027-03-08T00:00:00Z",
      employeesCsv: "id,name,roles,contractPercent\ne1,Anna,nurse,70%",
      shiftsCsv: "id,roleId,startsAt,endsAt\ns1,nurse,2027-03-01T06:00:00Z,2027-03-01T14:00:00Z",
    });
    assert.equal(dryRun.valid, true);
    assert.equal(dryRun.dataset, null);
    assert.equal(dryRun.contractBands["70%"], 1);

    const imported = await client.lab.importDataset("ws_1", {
      name: "Ward 4",
      siteId: "site-icu",
      timeZone: "Europe/Stockholm",
      windowStartsAt: "2027-03-01T00:00:00Z",
      windowEndsAt: "2027-03-08T00:00:00Z",
      employeesCsv: "id,name,roles,contractPercent\ne1,Anna,nurse,70%",
      shiftsCsv: "id,roleId,startsAt,endsAt\ns1,nurse,2027-03-01T06:00:00Z,2027-03-01T14:00:00Z",
    });
    assert.equal(imported.dataset?.id, "ds_1");

    const started = await client.lab.startExperiment("ws_1", {
      name: "Ward Trade-Off",
      datasetId: "ds_1",
      scenarios: [
        { id: "balanced", label: "Balanced", tradeOffProfile: "balanced" },
        { id: "fairer", label: "Fairer", tradeOffProfile: "fairer", resilienceShockCount: 1 },
      ],
    });
    assert.equal(started.status, "queued");

    const done = await client.lab.waitForExperiment("ws_1", started.id, { intervalMs: 10 });
    assert.equal(done.status, "completed");
    assert.equal(done.recommendedScenarioId, "fairer");
    assert.deepEqual(done.paretoFrontierIds, ["balanced", "fairer"]);
  });

  it("maps structured API errors to TraceSourceError", async () => {
    const client = new TraceSourceSchedulingClient({ apiKey: "ts_test_key", baseUrl });
    await assert.rejects(
      () => client.customers.delete("missing"),
      (err) => {
        assert.ok(err instanceof TraceSourceError);
        assert.equal(err.status, 404);
        assert.equal(err.code, "NOT_FOUND");
        assert.equal(err.requestId, "req_mock_123");
        return true;
      },
    );
  });

  it("verifies Standard Webhooks HMAC-SHA256 signatures, rotation headers, and rejects tampering/replay", () => {
    const secret = "whsec_test_secret_12345";
    const payload = JSON.stringify({ event: "roster.completed", rosterId: "ros_1" });
    const ts = 1798680000;
    const validSig = signWebhookPayload("del_1", ts, payload, secret);

    const verified = verifyWebhookSignature({
      payload,
      secret,
      headers: {
        "webhook-id": "del_1",
        "webhook-timestamp": String(ts),
        "webhook-signature": `v1,badRotationSig ${validSig}`,
      },
      nowSeconds: ts + 30,
    });
    assert.deepEqual(verified, { deliveryId: "del_1", timestamp: ts });

    assert.throws(
      () =>
        verifyWebhookSignature({
          payload: payload + " ",
          secret,
          headers: {
            "webhook-id": "del_1",
            "webhook-timestamp": String(ts),
            "webhook-signature": validSig,
          },
          nowSeconds: ts + 30,
        }),
      /verification failed/,
    );

    assert.throws(
      () =>
        verifyWebhookSignature({
          payload,
          secret,
          headers: {
            "webhook-id": "del_1",
            "webhook-timestamp": String(ts - 600),
            "webhook-signature": validSig,
          },
          nowSeconds: ts,
        }),
      /tolerance window/,
    );
  });
});
