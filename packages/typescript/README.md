# `@tracesource/scheduling`

Official, zero-dependency TypeScript / Node.js SDK for the **TraceSource Universal Scheduling Platform** (`rosters`, `jobs`, `machines` / `hybrid`), **Jev-first Setup Suggester** (`setup.suggest`), **What-If Experiments Lab**, and **Developer API**.

## Installation

```bash
npm install @tracesource/scheduling
```

Requires Node.js >= 18 (`fetch`, `node:crypto`). Zero external runtime dependencies.

## Quickstart

```ts
import { TraceSourceSchedulingClient, verifyWebhookSignature } from "@tracesource/scheduling";

const client = new TraceSourceSchedulingClient({
  apiKey: process.env.TRACESOURCE_API_KEY!,
  baseUrl: "https://api.tracesource.co",
});
```

### 0. Setup Suggester & Integration Kit (0 AI credits)

```ts
const setup = await client.setup.suggest({
  description: "Schedule CNC mills and paint lines with color changeovers and operator certifications.",
  sampleHeaders: ["machine_id", "setup_color", "duration_min", "predecessor", "operator_skill"],
  targetLanguage: "typescript",
  timeZone: "Europe/Stockholm",
});

console.log(setup.recommendedMode, setup.confidence);
console.log(setup.fieldMappingHints);
console.log(setup.integrationKit.codeSnippet);
```

### 1. Mode 1 — Workforce Rosters (`client.rosters` & `client.lab`)

```ts
const created = await client.rosters.create("hotel-12", {
  siteId: "hotel-stockholm",
  timeZone: "Europe/Stockholm",
  startsAt: "2027-03-01T00:00:00Z",
  endsAt: "2027-03-08T00:00:00Z",
  staff: [{ staffId: "e1", name: "Anna", roleIds: ["desk"], contractHoursPerWeek: 32 }],
  shifts: [{ shiftId: "s1", roleId: "desk", startsAt: "2027-03-01T06:00:00Z", endsAt: "2027-03-01T14:00:00Z" }],
  rules: { minRestHours: 11, maxDaysInARow: 6, weeklyRestHours: 35 },
});
const roster = await client.rosters.waitForCompletion("hotel-12", created.rosterId);
```

### 2. Mode 2 — Work Orders / Maintenance / Field Jobs (`client.jobs`)

```ts
const plan = await client.jobs.createPlan({
  window: { startsAt: "2027-03-01T00:00:00Z", endsAt: "2027-03-04T00:00:00Z", dates: ["2027-03-01", "2027-03-02", "2027-03-03"] },
  site: { id: "plant-north", timeZone: "Europe/Stockholm" },
  technicians: [
    { id: "tech-1", displayName: "Alex Lind", skills: [{ id: "hvac" }], dailyCapacityHours: 8, workingDates: ["2027-03-01", "2027-03-02", "2027-03-03"] },
  ],
  workOrders: [
    { id: "wo-101", reference: "WO-101", assetId: "chiller-01", priority: "p1", durationHours: 3.5, dueDate: "2027-03-01", requiredSkillIds: ["hvac"] },
  ],
  assetBlackouts: [{ assetId: "chiller-01", dates: ["2027-03-02"], reason: "Production run" }],
});

const jobExp = await client.jobs.runExperiment({
  baseRequest: {
    window: { dates: ["2027-03-01", "2027-03-02", "2027-03-03"] },
    site: { id: "plant-north", timeZone: "Europe/Stockholm" },
    technicians: [{ id: "tech-1", displayName: "Alex Lind", dailyCapacityHours: 8, workingDates: ["2027-03-01", "2027-03-02", "2027-03-03"] }],
    workOrders: [{ id: "wo-101", durationHours: 3.5, priority: "p1" }],
  },
  scenarios: [
    { id: "base", label: "Baseline" },
    { id: "extra_cap", label: "+20% Overtime Capacity", capacityMultiplier: 1.2 },
  ],
});
```

### 3. Mode 3 — Machines / Production Lines / Job-Shop (`client.machines`)

```ts
const machineRequest = {
  window: { startsAt: "2027-03-01T06:00:00Z", endsAt: "2027-03-02T22:00:00Z", timeZone: "Europe/Stockholm" },
  machines: [
    { id: "cnc-01", name: "5-Axis CNC #1", capabilities: ["milling"], hourlyCost: 110 },
    { id: "paint-01", name: "Powder Coat #1", capabilities: ["coating"], hourlyCost: 85 },
  ],
  jobs: [
    {
      id: "job-501",
      reference: "MO-501",
      priority: "p1",
      dueAt: "2027-03-01T18:00:00Z",
      operations: [
        { id: "op-501-mill", name: "Mill Bracket", requiredCapability: "milling", durationMinutes: 90, setupGroup: "alu-6061" },
        { id: "op-501-coat", name: "Coat Black", requiredCapability: "coating", durationMinutes: 45, setupGroup: "matte-black", predecessorOperationIds: ["op-501-mill"] },
      ],
    },
  ],
  changeoverRules: [{ machineId: "paint-01", fromSetupGroup: "matte-black", toSetupGroup: "gloss-white", minutes: 40 }],
  tradeOffProfile: "balanced" as const,
};

const check = await client.machines.check(machineRequest);
const solved = await client.machines.createPlan(machineRequest);
const exp = await client.machines.runExperiment({
  baseRequest: machineRequest,
  scenarios: [
    { id: "balanced", label: "Balanced", tradeOffProfile: "balanced" },
    { id: "min_changeover", label: "Min Changeover", tradeOffProfile: "min_changeover" },
  ],
});
```

### MCP Quickstart

Add TraceSource's hosted MCP server (`POST https://api.tracesource.co/mcp`) to Claude Code, Cursor, or Codex:

```json
{
  "mcpServers": {
    "tracesource": {
      "type": "http",
      "url": "https://api.tracesource.co/mcp",
      "headers": {
        "Authorization": "Bearer tf_ai_replace_with_workspace_ai_key"
      }
    }
  }
}
```

## Features

- Automatic UUID `Idempotency-Key` generation on mutating endpoints (`rosters.create`, `jobs.createPlan`, `jobs.runExperiment`, `machines.createPlan`, `machines.runExperiment`, etc.), preserved across automatic retries on `429 / 502 / 503 / 504`.
- Constant-time Standard Webhooks HMAC-SHA256 verification (`verifyWebhookSignature`).
- Full strict TypeScript declarations for all 3 scheduling modes and `setup.suggest`.
