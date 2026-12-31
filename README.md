# TraceSource Scheduling SDKs

Official, zero-dependency TypeScript (`@tracesource/scheduling`) and Python (`tracesource-scheduling`) server SDKs for:

1. **TraceSource Developer Scheduling API** (`/api/v1/developer/*` & `/api/v1/scheduling/*`) — multi-customer rostering, compliance checking, cover finding, minimal-change replanning, staff shifts/requests/time entries, short-lived mobile SDK tokens, and Standard Webhooks HMAC-SHA256 verification.
2. **TraceSource Scheduling Lab API** (`/api/v1/workspaces/{workspaceId}/scheduling/*`) — CSV/JSON/DataFrame sandbox dataset validation & import (supporting contract percentage bands `100%/80%/70%/on-call`, dated skills, and generic tags) plus deterministic multi-scenario What-If Experiments with Pareto ranking and sick-call resilience stress-tests.

## TypeScript / Node (`packages/typescript`)

```ts
import { TraceSourceSchedulingClient } from "@tracesource/scheduling";

const client = new TraceSourceSchedulingClient({
  apiKey: process.env.TRACESOURCE_API_KEY!,
  baseUrl: "https://api.tracesource.co",
});

// 1. Validate & import a CSV workforce dataset into a sandbox
const imported = await client.lab.importDataset(workspaceId, {
  name: "Ward 4 Q3",
  siteId: "site-icu",
  timeZone: "Europe/Stockholm",
  windowStartsAt: "2027-03-01T00:00:00Z",
  windowEndsAt: "2027-03-08T00:00:00Z",
  employeesCsv,
  shiftsCsv,
});

// 2. Run a deterministic 3-way What-If Experiment + sick-call resilience stress-test
const exp = await client.lab.startExperiment(workspaceId, {
  name: "Balanced vs Fairer vs Cheaper",
  datasetId: imported.dataset!.id,
  scenarios: [
    { id: "balanced", label: "Balanced", tradeOffProfile: "balanced", resilienceShockCount: 1 },
    { id: "fairer", label: "Fairer", tradeOffProfile: "fairer", portfolioSeeds: 2, resilienceShockCount: 1 },
    { id: "cheaper", label: "Cheaper", tradeOffProfile: "cheaper", resilienceShockCount: 1 },
  ],
});
const result = await client.lab.waitForExperiment(workspaceId, exp.id);
console.log("Recommended:", result.recommendedScenarioId, "Pareto:", result.paretoFrontierIds);
```

## Python (`packages/python`)

```python
from tracesource_scheduling import TraceSourceSchedulingClient

client = TraceSourceSchedulingClient(api_key=os.environ["TRACESOURCE_API_KEY"])

# Import straight from Python dicts, CSV files, or Pandas/Polars DataFrames:
imported = client.lab.import_records(
    workspace_id,
    name="Ward 4 Q3",
    site_id="site-icu",
    time_zone="Europe/Stockholm",
    window_starts_at="2027-03-01T00:00:00Z",
    window_ends_at="2027-03-08T00:00:00Z",
    employees=[
        {"id": "e1", "name": "Anna", "roles": ["nurse"], "contractPercent": "70%", "tags": ["senior", "mentor"]},
    ],
    shifts=[
        {"id": "s1", "roleId": "nurse", "startsAt": "2027-03-01T06:00:00Z", "endsAt": "2027-03-01T14:00:00Z"},
    ],
)
```

## Running Tests Locally

```bash
# TypeScript SDK (Node >= 18)
cd packages/typescript && npm test

# Python SDK (Python >= 3.10)
cd packages/python && PYTHONPATH=src python3 -m unittest discover -s tests -v
```
