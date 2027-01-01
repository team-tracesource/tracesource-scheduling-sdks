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
  let jobsRetryCounter = 0;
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

      if (parsed.pathname === "/api/v1/scheduling/jobs/plans" && req.method === "POST") {
        jobsRetryCounter++;
        if (jobsRetryCounter === 1) {
          res.statusCode = 503;
          res.setHeader("Retry-After", "0");
          res.end(JSON.stringify({ error: { code: "SOLVER_BUSY", message: "Job solver busy" } }));
          return;
        }
        res.statusCode = 200;
        res.end(
          JSON.stringify({
            data: {
              runId: body.runId ?? "job_run_1",
              snapshotVersion: 1,
              status: "completed",
              score: { hard: 0, soft: -10, feasible: true },
              assignments: [
                {
                  workOrderId: "wo-101",
                  reference: "WO-101",
                  technicianId: "tech-1",
                  scheduledDate: "2027-03-01",
                  assetId: "chiller-01",
                  priority: "p1",
                  dueDate: "2027-03-01",
                  onTime: true,
                  durationAssumed: false,
                  pinned: false,
                  keptTechnician: false,
                  keptDate: false,
                },
              ],
              unscheduledWorkOrders: [
                {
                  workOrderId: "wo-102",
                  reference: "WO-102",
                  eligibleTechnicianCount: 0,
                  deferral: {
                    code: "NO_ELIGIBLE_TECHNICIAN",
                    summary: "No technician holds required skill 'cryogenics'.",
                    blockingFactors: ["requiredSkillHeld"],
                    actionableHint: "Assign a technician with skill 'cryogenics'.",
                  },
                },
              ],
              metrics: {
                solveMillis: 42,
                terminatedBy: "unimprovedStepCount",
                deterministic: true,
                randomSeed: 0,
                technicianCount: body.technicians.length,
                workOrderCount: body.workOrders.length,
                planningDayCount: body.window.dates.length,
                scheduledCount: 1,
              },
            },
          }),
        );
        return;
      }

      if (parsed.pathname === "/api/v1/scheduling/jobs/experiments" && req.method === "POST") {
        res.statusCode = 200;
        res.end(
          JSON.stringify({
            data: {
              runId: body.runId ?? "job_exp_1",
              recommendedScenarioId: "plus_capacity",
              paretoFrontierIds: ["baseline", "plus_capacity"],
              scenarios: [
                {
                  id: "baseline",
                  label: "Baseline",
                  feasible: true,
                  scheduledCount: 1,
                  deferredCount: 1,
                  p1OnTimeCount: 1,
                  totalWorkOrders: 2,
                  lateDaysTotal: 0,
                  paretoOptimal: true,
                  recommended: false,
                },
                {
                  id: "plus_capacity",
                  label: "+20% Capacity",
                  feasible: true,
                  scheduledCount: 2,
                  deferredCount: 0,
                  p1OnTimeCount: 1,
                  totalWorkOrders: 2,
                  lateDaysTotal: 0,
                  paretoOptimal: true,
                  recommended: true,
                },
              ],
            },
          }),
        );
        return;
      }

      if (parsed.pathname === "/api/v1/scheduling/machines/plans" && req.method === "POST") {
        res.statusCode = 200;
        res.end(
          JSON.stringify({
            data: {
              runId: body.runId ?? "mach_run_1",
              status: "completed",
              feasible: true,
              hardScore: 0,
              mediumScore: 0,
              softScore: -35,
              tradeOffProfile: body.tradeOffProfile ?? "balanced",
              deterministic: true,
              solveMillis: 55,
              assignments: [
                {
                  operationId: "op-501-mill",
                  jobId: "job-501",
                  jobReference: "MO-501",
                  operationName: "Mill Bracket",
                  machineId: "cnc-01",
                  machineName: "5-Axis CNC #1",
                  operatorId: "op-01",
                  startsAt: "2027-03-01T06:00:00Z",
                  endsAt: "2027-03-01T07:30:00Z",
                  setupGroup: "alu-6061",
                  changeoverMinutes: 0,
                  durationMinutes: 90,
                  sequenceIndex: 0,
                  onTime: true,
                  lateMinutes: 0,
                  pinned: false,
                },
              ],
              unassigned: [],
              violations: [],
              machineSummaries: [
                {
                  machineId: "cnc-01",
                  machineName: "5-Axis CNC #1",
                  assignedOperationCount: 1,
                  totalRunMinutes: 90,
                  totalChangeoverMinutes: 0,
                  utilizationPercent: 18.75,
                  estimatedCost: 165.0,
                },
              ],
              metrics: {
                totalOperations: 1,
                assignedOperations: 1,
                unassignedOperations: 0,
                makespanMinutes: 90,
                totalChangeoverMinutes: 0,
                totalLateMinutes: 0,
                onTimeJobs: 1,
                totalJobs: 1,
                averageUtilizationPercent: 18.75,
                estimatedTotalCost: 165.0,
              },
            },
          }),
        );
        return;
      }

      if (parsed.pathname === "/api/v1/scheduling/machines/checks" && req.method === "POST") {
        res.statusCode = 200;
        res.end(
          JSON.stringify({
            data: {
              runId: body.runId ?? "mach_chk_1",
              feasible: false,
              hardScore: -1,
              mediumScore: 0,
              softScore: 0,
              unassigned: [],
              violations: [
                {
                  code: "MACHINE_BLACKOUT_OVERLAP",
                  severity: "hard",
                  message: "Operation op-501-coat overlaps planned blackout on paint-01.",
                  operationId: "op-501-coat",
                  machineId: "paint-01",
                  impact: -1,
                },
              ],
              metrics: {
                totalOperations: 2,
                assignedOperations: 2,
                unassignedOperations: 0,
                makespanMinutes: 180,
                totalChangeoverMinutes: 15,
                totalLateMinutes: 0,
                onTimeJobs: 1,
                totalJobs: 1,
                averageUtilizationPercent: 25.0,
              },
            },
          }),
        );
        return;
      }

      if (parsed.pathname === "/api/v1/scheduling/machines/experiments" && req.method === "POST") {
        res.statusCode = 200;
        res.end(
          JSON.stringify({
            data: {
              runId: body.runId ?? "mach_exp_1",
              recommendedScenarioId: "min_changeover",
              paretoFrontierIds: ["balanced", "min_changeover"],
              scenarios: [
                {
                  id: "balanced",
                  label: "Balanced",
                  tradeOffProfile: "balanced",
                  feasible: true,
                  paretoOptimal: true,
                  recommended: false,
                  headlineDelta: "Baseline makespan 240m, changeover 45m",
                  metrics: {
                    totalOperations: 4,
                    assignedOperations: 4,
                    unassignedOperations: 0,
                    makespanMinutes: 240,
                    totalChangeoverMinutes: 45,
                    totalLateMinutes: 0,
                    onTimeJobs: 2,
                    totalJobs: 2,
                    averageUtilizationPercent: 62.5,
                  },
                },
                {
                  id: "min_changeover",
                  label: "Minimize Changeovers",
                  tradeOffProfile: "min_changeover",
                  feasible: true,
                  paretoOptimal: true,
                  recommended: true,
                  headlineDelta: "-30m changeover vs baseline",
                  metrics: {
                    totalOperations: 4,
                    assignedOperations: 4,
                    unassignedOperations: 0,
                    makespanMinutes: 225,
                    totalChangeoverMinutes: 15,
                    totalLateMinutes: 0,
                    onTimeJobs: 2,
                    totalJobs: 2,
                    averageUtilizationPercent: 68.0,
                  },
                },
              ],
            },
          }),
        );
        return;
      }

      if (parsed.pathname === "/api/v1/scheduling/setup/suggest" && req.method === "POST") {
        res.statusCode = 200;
        if (body.targetLanguage === "python") {
          res.end(
            JSON.stringify({
              data: {
                recommendedMode: "hybrid",
                confidence: 0.91,
                needsAiRefinement: false,
                reasoning: "Matched CNC machines and certified operator co-allocation.",
                detectedSignals: [
                  { category: "machines", source: "description", token: "cnc", weight: 3.0 },
                ],
                starterRules: { mode: "hybrid", constraints: { enforcePrecedence: true } },
                starterPayload: { window: { startsAt: "2027-03-01T06:00:00Z", endsAt: "2027-03-02T22:00:00Z" } },
                fieldMappingHints: [
                  { sourceHeader: "machine_id", targetField: "machines[].id", confidence: 0.96, mode: "machines" },
                ],
                integrationKit: {
                  mode: "hybrid",
                  primaryLanguage: "python",
                  endpointPath: "/api/v1/scheduling/machines/plans",
                  installCommands: { python: "pip install tracesource-scheduling" },
                  python: "client.machines.create_plan(payload)",
                  webhookVerifier: "verify_webhook_signature(...)",
                  mcpConfig: '{"mcpServers":{"tracesource":{"type":"http","url":"https://api.tracesource.co/mcp"}}}',
                  recommendedMcpTools: ["scheduling_suggest_setup", "scheduling_solve_machines"],
                },
              },
            }),
          );
          return;
        }
        res.end(
          JSON.stringify({
            data: {
              recommendedMode: "machines",
              confidence: 0.94,
              needsAiRefinement: false,
              reasoning: "Matched CNC machine, setup_group changeover, and predecessor routing signals.",
              detectedSignals: ["cnc", "setup_group", "changeover"],
              starterRules: {
                respectOperatingWindows: true,
                respectBlackouts: true,
                enforcePrecedence: true,
                defaultChangeoverMinutes: 15,
              },
              starterPayload: {
                window: { startsAt: "2027-03-01T06:00:00Z", endsAt: "2027-03-02T22:00:00Z", timeZone: body.timeZone ?? "UTC" },
                machines: [],
                jobs: [],
              },
              fieldMappingHints: [
                { sourceHeader: "machine_id", targetField: "machines[].id", confidence: 0.96 },
                { sourceHeader: "setup_color", targetField: "jobs[].operations[].setupGroup", confidence: 0.95 },
              ],
              integrationKit: {
                mode: "machines",
                language: body.targetLanguage ?? "typescript",
                installCommand: "npm install @tracesource/scheduling",
                codeSnippet: "await client.machines.createPlan(payload);",
                webhookSnippet: "verifyWebhookSignature({ payload, headers, secret })",
                mcpConfigSnippet: '{"mcpServers":{"tracesource":{"type":"http","url":"https://api.tracesource.co/mcp"}}}',
              },
            },
          }),
        );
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

  it("supports Mode 2 jobs.createPlan (with retry & preserved Idempotency-Key) and jobs.runExperiment", async () => {
    const client = new TraceSourceSchedulingClient({ apiKey: "ts_live_key", baseUrl });
    const jobInput = {
      window: {
        startsAt: "2027-03-01T00:00:00Z",
        endsAt: "2027-03-04T00:00:00Z",
        dates: ["2027-03-01", "2027-03-02", "2027-03-03"],
      },
      site: { id: "plant-north", timeZone: "Europe/Stockholm" },
      technicians: [
        {
          id: "tech-1",
          displayName: "Alex Lind",
          siteId: "plant-north",
          skills: [{ id: "hvac" }],
          dailyCapacityHours: 8,
          workingDates: ["2027-03-01", "2027-03-02", "2027-03-03"],
        },
      ],
      workOrders: [
        {
          id: "wo-101",
          reference: "WO-101",
          assetId: "chiller-01",
          priority: "p1",
          durationHours: 3.5,
          dueDate: "2027-03-01",
          requiredSkillIds: ["hvac"],
        },
        {
          id: "wo-102",
          reference: "WO-102",
          priority: "p2",
          durationHours: 2,
          requiredSkillIds: ["cryogenics"],
        },
      ],
      assetBlackouts: [{ assetId: "chiller-01", dates: ["2027-03-02"], reason: "Production peak" }],
    };

    const plan = await client.jobs.createPlan(jobInput);
    assert.equal(plan.status, "completed");
    assert.equal(plan.assignments.length, 1);
    assert.equal(plan.assignments[0].technicianId, "tech-1");
    assert.equal(plan.unscheduledWorkOrders[0].deferral?.code, "NO_ELIGIBLE_TECHNICIAN");

    const jobPlanReqs = requests.filter((r) => r.url === "/api/v1/scheduling/jobs/plans");
    assert.equal(jobPlanReqs.length, 2);
    assert.ok(jobPlanReqs[0].headers["idempotency-key"]);
    assert.equal(jobPlanReqs[0].headers["idempotency-key"], jobPlanReqs[1].headers["idempotency-key"]);

    const exp = await client.jobs.runExperiment(
      {
        baseRequest: jobInput,
        scenarios: [
          { id: "baseline", label: "Baseline" },
          { id: "plus_capacity", label: "+20% Capacity", capacityMultiplier: 1.2 },
        ],
      },
      { idempotencyKey: "job-exp-idem-1" },
    );
    assert.equal(exp.recommendedScenarioId, "plus_capacity");
    assert.deepEqual(exp.paretoFrontierIds, ["baseline", "plus_capacity"]);
    const expReq = requests.find((r) => r.url === "/api/v1/scheduling/jobs/experiments");
    assert.equal(expReq.headers["idempotency-key"], "job-exp-idem-1");
  });

  it("supports Mode 3 machines.createPlan, machines.check, and machines.runExperiment", async () => {
    const client = new TraceSourceSchedulingClient({ apiKey: "ts_live_key", baseUrl });
    const machineInput = {
      window: {
        startsAt: "2027-03-01T06:00:00Z",
        endsAt: "2027-03-02T22:00:00Z",
        timeZone: "Europe/Stockholm",
      },
      machines: [
        {
          id: "cnc-01",
          name: "5-Axis CNC #1",
          capabilities: ["milling"],
          hourlyCost: 110,
          operatingWindows: [{ startsAt: "2027-03-01T06:00:00Z", endsAt: "2027-03-01T22:00:00Z" }],
        },
      ],
      operators: [
        {
          id: "op-01",
          name: "Samira Patel",
          skillIds: ["cnc-cert"],
          availableWindows: [{ startsAt: "2027-03-01T06:00:00Z", endsAt: "2027-03-01T14:00:00Z" }],
        },
      ],
      jobs: [
        {
          id: "job-501",
          reference: "MO-501",
          priority: "p1",
          dueAt: "2027-03-01T18:00:00Z",
          operations: [
            {
              id: "op-501-mill",
              name: "Mill Bracket",
              requiredCapability: "milling",
              durationMinutes: 90,
              setupGroup: "alu-6061",
              requiredOperatorSkillIds: ["cnc-cert"],
            },
          ],
        },
      ],
      changeoverRules: [{ machineId: "cnc-01", fromSetupGroup: "alu-6061", toSetupGroup: "steel-316", minutes: 35 }],
      tradeOffProfile: "balanced",
    };

    const plan = await client.machines.createPlan(machineInput);
    assert.equal(plan.feasible, true);
    assert.equal(plan.assignments[0].machineId, "cnc-01");
    assert.equal(plan.assignments[0].operatorId, "op-01");
    assert.equal(plan.metrics?.makespanMinutes, 90);
    const planReq = requests.find((r) => r.url === "/api/v1/scheduling/machines/plans");
    assert.ok(planReq.headers["idempotency-key"]);

    const check = await client.machines.check(machineInput);
    assert.equal(check.feasible, false);
    assert.equal(check.violations[0].code, "MACHINE_BLACKOUT_OVERLAP");
    const checkReq = requests.find((r) => r.url === "/api/v1/scheduling/machines/checks");
    assert.equal(checkReq.headers["idempotency-key"], undefined);

    const exp = await client.machines.runExperiment({
      baseRequest: machineInput,
      scenarios: [
        { id: "balanced", label: "Balanced", tradeOffProfile: "balanced" },
        { id: "min_changeover", label: "Minimize Changeovers", tradeOffProfile: "min_changeover", changeoverMultiplier: 0.5 },
      ],
    });
    assert.equal(exp.recommendedScenarioId, "min_changeover");
    assert.deepEqual(exp.paretoFrontierIds, ["balanced", "min_changeover"]);
    const expReq = requests.find((r) => r.url === "/api/v1/scheduling/machines/experiments");
    assert.ok(expReq.headers["idempotency-key"]);
  });

  it("supports Jev-first 0-credit setup.suggest with headers, language, and integrationKit", async () => {
    const client = new TraceSourceSchedulingClient({ apiKey: "ts_live_key", baseUrl });
    const suggestion = await client.setup.suggest({
      description: "Schedule 12 CNC mills and powder coat lines with color changeovers and precedence.",
      sampleHeaders: ["machine_id", "setup_color", "duration_min", "predecessor"],
      appModuleNames: ["machines", "production-orders"],
      targetLanguage: "typescript",
      timeZone: "Europe/Stockholm",
    });

    assert.equal(suggestion.recommendedMode, "machines");
    assert.equal(suggestion.confidence, 0.94);
    assert.equal(suggestion.needsAiRefinement, false);
    assert.equal(suggestion.fieldMappingHints.length, 2);
    assert.equal(suggestion.fieldMappingHints[1].targetField, "jobs[].operations[].setupGroup");
    assert.equal(suggestion.integrationKit.language, "typescript");
    assert.match(suggestion.integrationKit.mcpConfigSnippet, /\/mcp/);

    const req = requests.find((r) => r.url === "/api/v1/scheduling/setup/suggest");
    assert.equal(req.body.targetLanguage, "typescript");
    assert.deepEqual(req.body.sampleHeaders, ["machine_id", "setup_color", "duration_min", "predecessor"]);

    // Also verifies normalization of rich Api SchedulingIntegrationKit fields into compact aliases
    const rich = await client.setup.suggest({
      description: "Schedule CNC mills with certified operators",
      sampleHeaders: ["machine_id"],
      targetLanguage: "python",
    });
    assert.equal(rich.recommendedMode, "hybrid");
    assert.equal(rich.integrationKit.language, "python");
    assert.equal(rich.integrationKit.installCommand, "pip install tracesource-scheduling");
    assert.equal(rich.integrationKit.codeSnippet, "client.machines.create_plan(payload)");
    assert.equal(rich.integrationKit.webhookSnippet, "verify_webhook_signature(...)");
    assert.match(rich.integrationKit.mcpConfigSnippet ?? "", /\/mcp/);
  });
});
