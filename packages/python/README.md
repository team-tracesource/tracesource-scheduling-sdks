# `tracesource-scheduling`

Official Python SDK for the **TraceSource Universal Scheduling Platform** (`rosters`, `jobs`, `machines` / `hybrid`), **Jev-first Setup Suggester** (`setup.suggest`), **CSV/DataFrame builders**, **What-If Experiments Lab**, and **Developer API**.

Built with **Pydantic v2** camelCase models and a zero-dependency stdlib HTTP transport with automatic `Idempotency-Key` propagation and bounded retries on `429 / 502 / 503 / 504`.

## Installation

```bash
pip install tracesource-scheduling
```

Requires Python >= 3.10 and `pydantic >= 2.0`. Pandas and Polars DataFrames are duck-typed with zero extra dependencies.

## Quickstart

```python
import os
from tracesource_scheduling import (
    TraceSourceSchedulingClient,
    JobExperimentInput,
    JobExperimentScenarioInput,
    MachineExperimentInput,
    MachineExperimentScenarioInput,
    jobs_from_csv,
    machines_from_csv,
)

client = TraceSourceSchedulingClient(api_key=os.environ["TRACESOURCE_API_KEY"])
```

### 0. Setup Suggester & Integration Kit (0 AI credits)

```python
suggestion = client.setup.suggest(
    description="Schedule CNC machines and certified operators with color changeovers and precedence.",
    sample_headers=["machine_id", "setup_color", "duration_min", "predecessor", "operator_skill"],
    target_language="python",
    time_zone="Europe/Stockholm",
)

print(suggestion.recommended_mode, suggestion.confidence)
print(suggestion.integration_kit.install_command)
print(suggestion.integration_kit.mcp_config_snippet)
```

### 1. Mode 1 — Workforce Rosters (`client.rosters` & `client.lab`)

```python
created = client.rosters.create("hotel-12", {
    "siteId": "hotel-stockholm",
    "timeZone": "Europe/Stockholm",
    "startsAt": "2027-03-01T00:00:00Z",
    "endsAt": "2027-03-08T00:00:00Z",
    "staff": [{"staffId": "e1", "name": "Anna", "roleIds": ["desk"], "contractHoursPerWeek": 32}],
    "shifts": [{"shiftId": "s1", "roleId": "desk", "startsAt": "2027-03-01T06:00:00Z", "endsAt": "2027-03-01T14:00:00Z"}],
})
roster = client.rosters.wait_for_completion("hotel-12", created["rosterId"])
```

### 2. Mode 2 — Work Orders / Maintenance / Field Jobs (`client.jobs` + `jobs_from_csv`)

`jobs_from_csv` accepts CSV strings, `pathlib.Path` files, Pandas/Polars DataFrames, or lists of dicts and returns a validated `JobPlanInput` Pydantic model:

```python
job_input = jobs_from_csv(
    technicians_csv="id,displayName,skills,dailyCapacityHours\ntech-1,Alex Lind,hvac;electrical,8\n",
    work_orders_csv="id,reference,assetId,priority,durationHours,dueDate,requiredSkillIds\nwo-101,WO-101,chiller-01,p1,3.5,2027-03-01,hvac\n",
    blackouts_csv="assetId,dates,reason\nchiller-01,2027-03-02,Peak production run\n",
    site_id="plant-north",
    time_zone="Europe/Stockholm",
    window_starts_at="2027-03-01T00:00:00Z",
    window_ends_at="2027-03-04T00:00:00Z",
)

plan = client.jobs.create_plan(job_input)
print("Scheduled:", len(plan.assignments), "Unscheduled:", len(plan.unscheduled_work_orders))

exp = client.jobs.run_experiment(
    JobExperimentInput(
        base_request=job_input,
        scenarios=[
            JobExperimentScenarioInput(id="base", label="Baseline"),
            JobExperimentScenarioInput(id="overtime", label="+20% Capacity", capacity_multiplier=1.2),
        ],
    )
)
print("Recommended:", exp.recommended_scenario_id)
```

### 3. Mode 3 — Machines / Production Lines / Job-Shop (`client.machines` + `machines_from_csv`)

`machines_from_csv` groups operation rows by `jobId` into `jobs[].operations[]` and builds a validated `MachinePlanInput`:

```python
machine_input = machines_from_csv(
    machines_csv="id,name,capabilities,hourlyCost\ncnc-01,5-Axis CNC #1,milling,110\npaint-01,Powder Coat #1,coating,85\n",
    operations_csv=(
        "id,jobId,jobReference,name,requiredCapability,durationMinutes,setupGroup,predecessorOperationIds,priority,dueAt\n"
        "op-501-mill,job-501,MO-501,Mill Bracket,milling,90,alu-6061,,p1,2027-03-01T18:00:00Z\n"
        "op-501-coat,job-501,MO-501,Coat Black,coating,45,matte-black,op-501-mill,p1,2027-03-01T18:00:00Z\n"
    ),
    changeovers_csv="machineId,fromSetupGroup,toSetupGroup,minutes\npaint-01,matte-black,gloss-white,40\n",
    operators_csv="id,name,skillIds\nop-01,Samira Patel,cnc-cert\n",
    time_zone="Europe/Stockholm",
    window_starts_at="2027-03-01T06:00:00Z",
    window_ends_at="2027-03-02T22:00:00Z",
)

check = client.machines.check(machine_input)
solved = client.machines.create_plan(machine_input)
exp = client.machines.run_experiment(
    MachineExperimentInput(
        base_request=machine_input,
        scenarios=[
            MachineExperimentScenarioInput(id="balanced", label="Balanced", trade_off_profile="balanced"),
            MachineExperimentScenarioInput(id="min_changeover", label="Min Changeover", trade_off_profile="min_changeover"),
        ],
    )
)
print("Recommended:", exp.recommended_scenario_id, "Pareto:", exp.pareto_frontier_ids)
```

### MCP Quickstart

Connect Claude Code, Cursor, or Codex to TraceSource's MCP server (`POST https://api.tracesource.co/mcp`):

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
