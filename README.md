# TraceSource Scheduling SDKs

Official TypeScript (`@tracesource/scheduling`, zero runtime dependencies) and Python (`tracesource-scheduling`, Pydantic v2 models + zero HTTP dependencies) server SDKs for **TraceSource Universal Scheduling**:

1. **Mode 1 — Workforce Rosters (`client.rosters` & `client.lab`)** — fixed-slot staff rostering, compliance checks, cover finding, minimal-change replanning, CSV/DataFrame sandbox imports, and deterministic multi-scenario What-If Experiments with Pareto ranking and sick-call resilience tests.
2. **Mode 2 — Jobs / Work Orders / Field Maintenance (`client.jobs`)** — technician + local-date dispatch with required skills, daily hour capacities, asset blackouts, P1/due-date ordering, justified deferrals, and multi-scenario capacity/blackout experiments (`/api/v1/scheduling/jobs/*`).
3. **Mode 3 — Machines / Production Lines / Job-Shop (`client.machines`)** — multi-operation production routing across machines and optional certified operators (`hybrid`), sequence-dependent changeovers, operation precedence DAGs, operating windows, blackouts, schedule checks, and trade-off experiments (`/api/v1/scheduling/machines/*`).
4. **Jev-First 0-Credit Setup Suggester (`client.setup.suggest`)** — deterministic classifier that recommends `rosters`, `jobs`, `machines`, or `hybrid` from a plain-English description, sample CSV/DB headers, or module names, returning starter rules, a runnable starter payload, EU AI Act-safe field mapping hints, and ready-to-paste SDK/webhook/MCP snippets (`/api/v1/scheduling/setup/suggest`).

---

## TypeScript / Node (`packages/typescript`)

```bash
npm install @tracesource/scheduling
```

```ts
import { TraceSourceSchedulingClient } from "@tracesource/scheduling";

const client = new TraceSourceSchedulingClient({
  apiKey: process.env.TRACESOURCE_API_KEY!,
  baseUrl: "https://api.tracesource.co",
});

// 0. Jev-first 0-credit Setup Suggester & Integration Kit
const setup = await client.setup.suggest({
  description: "Schedule 8 CNC mills and powder coat lines with color changeovers and certified operators.",
  sampleHeaders: ["machine_id", "setup_color", "duration_min", "predecessor", "operator_skill"],
  targetLanguage: "typescript",
  timeZone: "Europe/Stockholm",
});
console.log(setup.recommendedMode, setup.confidence, setup.integrationKit.mcpConfigSnippet);

// 1. Mode 1 — Rosters (fixed shifts, EU rest limits, contract hours)
const roster = await client.rosters.create("hotel-12", {
  siteId: "hotel-stockholm",
  timeZone: "Europe/Stockholm",
  startsAt: "2027-03-01T00:00:00Z",
  endsAt: "2027-03-08T00:00:00Z",
  staff: [{ staffId: "e1", name: "Anna", roleIds: ["desk"], contractHoursPerWeek: 32 }],
  shifts: [{ shiftId: "s1", roleId: "desk", startsAt: "2027-03-01T06:00:00Z", endsAt: "2027-03-01T14:00:00Z" }],
  rules: { minRestHours: 11, maxDaysInARow: 6, weeklyRestHours: 35 },
});
const completedRoster = await client.rosters.waitForCompletion("hotel-12", roster.rosterId);

// 2. Mode 2 — Jobs / Maintenance / Field Work Orders
const jobPlan = await client.jobs.createPlan({
  window: { startsAt: "2027-03-01T00:00:00Z", endsAt: "2027-03-04T00:00:00Z", dates: ["2027-03-01", "2027-03-02", "2027-03-03"] },
  site: { id: "plant-north", timeZone: "Europe/Stockholm" },
  technicians: [
    { id: "tech-1", displayName: "Alex Lind", skills: [{ id: "hvac" }], dailyCapacityHours: 8, workingDates: ["2027-03-01", "2027-03-02", "2027-03-03"] },
  ],
  workOrders: [
    { id: "wo-101", reference: "WO-101", assetId: "chiller-01", priority: "p1", durationHours: 3.5, dueDate: "2027-03-01", requiredSkillIds: ["hvac"] },
  ],
  assetBlackouts: [{ assetId: "chiller-01", dates: ["2027-03-02"], reason: "Peak production run" }],
});

// 3. Mode 3 — Machines / Production Lines / Job-Shop (+ optional operators)
const machinePlan = await client.machines.createPlan({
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
  tradeOffProfile: "min_changeover",
});

// Compare scenarios across trade-off profiles or simulated machine breakdowns:
const machineExp = await client.machines.runExperiment({
  baseRequest: {
    window: { startsAt: "2027-03-01T06:00:00Z", endsAt: "2027-03-02T22:00:00Z", timeZone: "Europe/Stockholm" },
    machines: [{ id: "cnc-01", name: "5-Axis CNC #1", capabilities: ["milling"] }],
    jobs: [{ id: "job-501", reference: "MO-501", operations: [{ id: "op-1", name: "Mill", requiredCapability: "milling", durationMinutes: 90 }] }],
  },
  scenarios: [
    { id: "balanced", label: "Balanced", tradeOffProfile: "balanced" },
    { id: "min_changeover", label: "Min Changeover", tradeOffProfile: "min_changeover" },
  ],
});
console.log("Recommended:", machineExp.recommendedScenarioId, "Pareto:", machineExp.paretoFrontierIds);
```

---

## Python (`packages/python`)

```bash
pip install tracesource-scheduling
```

```python
import os
from tracesource_scheduling import (
    TraceSourceSchedulingClient,
    jobs_from_csv,
    machines_from_csv,
    MachineExperimentInput,
    MachineExperimentScenarioInput,
)

client = TraceSourceSchedulingClient(api_key=os.environ["TRACESOURCE_API_KEY"])

# 0. Jev-first 0-credit Setup Suggester
suggestion = client.setup.suggest(
    description="Dispatch HVAC & electrical technicians to work orders with asset blackouts",
    sample_headers=["work_order_id", "technician_id", "duration_hours", "asset_id"],
    target_language="python",
    time_zone="Europe/Stockholm",
)
print(suggestion.recommended_mode, suggestion.confidence)

# 1. Mode 1 — Rosters / Lab CSV & DataFrame import
imported = client.lab.import_records(
    workspace_id,
    name="Ward 4 Q3",
    site_id="site-icu",
    time_zone="Europe/Stockholm",
    window_starts_at="2027-03-01T00:00:00Z",
    window_ends_at="2027-03-08T00:00:00Z",
    employees=[{"id": "e1", "name": "Anna", "roles": ["nurse"], "contractPercent": "70%", "tags": ["senior"]}],
    shifts=[{"id": "s1", "roleId": "nurse", "startsAt": "2027-03-01T06:00:00Z", "endsAt": "2027-03-01T14:00:00Z"}],
)

# 2. Mode 2 — Jobs from CSV strings, Path objects, or Pandas/Polars DataFrames
job_input = jobs_from_csv(
    technicians_csv,
    work_orders_csv,
    blackouts_csv=blackouts_csv,
    site_id="plant-north",
    time_zone="Europe/Stockholm",
    window_starts_at="2027-03-01T00:00:00Z",
    window_ends_at="2027-03-04T00:00:00Z",
)
job_plan = client.jobs.create_plan(job_input)
print("Scheduled:", len(job_plan.assignments), "Deferred:", len(job_plan.unscheduled_work_orders))

# 3. Mode 3 — Machines / Job-Shop from CSV or DataFrames
machine_input = machines_from_csv(
    machines_csv,
    operations_csv,
    changeovers_csv=changeovers_csv,
    operators_csv=operators_csv,
    time_zone="Europe/Stockholm",
    window_starts_at="2027-03-01T06:00:00Z",
    window_ends_at="2027-03-02T22:00:00Z",
)
check = client.machines.check(machine_input)
machine_plan = client.machines.create_plan(machine_input)
machine_exp = client.machines.run_experiment(
    MachineExperimentInput(
        base_request=machine_input,
        scenarios=[
            MachineExperimentScenarioInput(id="balanced", label="Balanced", trade_off_profile="balanced"),
            MachineExperimentScenarioInput(id="min_changeover", label="Min Changeover", trade_off_profile="min_changeover"),
        ],
    )
)
print("Recommended:", machine_exp.recommended_scenario_id)
```

---

## MCP Quickstart (Claude Code, Cursor, Codex)

Connect any MCP-compatible AI coding agent directly to TraceSource's stateless JSON-RPC 2.0 MCP endpoint (`POST /mcp`) using a workspace AI tools key (`tf_ai_...`) with `scheduling:read` and `scheduling:draft` permissions:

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

Available Universal Scheduling MCP tools (strictly read-only or dry-run draft — nothing is published without human confirmation):
- **Setup & Integration**: `scheduling_suggest_setup`, `scheduling_generate_integration_kit`
- **Mode 1 (Rosters)**: `scheduling_list_apps`, `scheduling_validate_dataset`, `scheduling_check_roster`, `scheduling_plan_roster`, `scheduling_run_experiment`
- **Mode 2 (Jobs)**: `scheduling_solve_jobs`
- **Mode 3 (Machines & Hybrid)**: `scheduling_solve_machines`, `scheduling_run_machine_experiment`

---

## Running Tests Locally

```bash
# TypeScript SDK (Node >= 18)
cd packages/typescript && npm run build && npm test

# Python SDK (Python >= 3.10, Pydantic >= 2.0)
cd packages/python && PYTHONPATH=src python3 -m unittest discover -s tests -v
```
