from __future__ import annotations

import time
import urllib.parse
from pathlib import Path
from typing import Any, Iterable, Mapping

from .csv_helpers import dataframe_to_csv, jobs_from_csv, load_csv_file, machines_from_csv, records_to_csv
from .http import HttpTransport
from .models import (
    JobExperimentInput,
    JobExperimentResult,
    JobPlanInput,
    JobPlanResult,
    MachineCheckResult,
    MachineExperimentInput,
    MachineExperimentResult,
    MachinePlanInput,
    MachinePlanResult,
    SuggestSetupInput,
    SuggestSetupResult,
    TraceSourceModel,
)
from .webhooks import sign_webhook_payload, verify_webhook_signature

_TERMINAL_STATUSES = frozenset({"completed", "failed", "cancelled", "published", "stale"})


class TraceSourceSchedulingClient:
    """Official synchronous client for the TraceSource Scheduling Platform & Developer API."""

    def __init__(
        self,
        api_key: str,
        *,
        base_url: str = "https://api.tracesource.co",
        timeout_seconds: float = 30.0,
        max_retries: int = 2,
    ) -> None:
        self._http = HttpTransport(
            api_key=api_key,
            base_url=base_url,
            timeout_seconds=timeout_seconds,
            max_retries=max_retries,
        )
        self.customers = CustomersApi(self._http)
        self.tokens = TokensApi(self._http)
        self.webhooks = WebhooksApi(self._http)
        self.rosters = RostersApi(self._http)
        self.jobs = JobsApi(self._http)
        self.machines = MachinesApi(self._http)
        self.setup = SetupApi(self._http)
        self.staff = StaffApi(self._http)
        self.lab = SchedulingLabApi(self._http)


class CustomersApi:
    def __init__(self, http: HttpTransport) -> None:
        self._http = http

    def list(self, *, cursor: str | None = None, limit: int | None = None) -> dict[str, Any]:
        return self._http.request("GET", "/api/v1/developer/customers", query={"cursor": cursor, "limit": limit})

    def upsert(
        self,
        customer_id: str,
        *,
        name: str,
        time_zone: str,
        swaps_need_approval: bool = True,
    ) -> dict[str, Any]:
        return self._http.request(
            "PUT",
            f"/api/v1/developer/customers/{_q(customer_id)}",
            body={"name": name, "timeZone": time_zone, "swapsNeedApproval": swaps_need_approval},
        )

    def delete(self, customer_id: str) -> None:
        self._http.request("DELETE", f"/api/v1/developer/customers/{_q(customer_id)}")

    def delete_user(self, customer_id: str, user_id: str) -> None:
        self._http.request("DELETE", f"/api/v1/developer/customers/{_q(customer_id)}/users/{_q(user_id)}")


class TokensApi:
    def __init__(self, http: HttpTransport) -> None:
        self._http = http

    def create_end_user_token(self, *, customer_id: str, user_id: str, scopes: list[str]) -> dict[str, Any]:
        return self._http.request(
            "POST",
            "/api/v1/developer/end-user-tokens",
            body={"customerId": customer_id, "userId": user_id, "scopes": scopes},
        )


class WebhooksApi:
    verify_signature = staticmethod(verify_webhook_signature)
    sign_payload = staticmethod(sign_webhook_payload)

    def __init__(self, http: HttpTransport) -> None:
        self._http = http

    def list(self, *, cursor: str | None = None, limit: int | None = None) -> dict[str, Any]:
        return self._http.request("GET", "/api/v1/developer/webhooks", query={"cursor": cursor, "limit": limit})

    def create(self, *, url: str, events: list[str], idempotency_key: str | None = None) -> dict[str, Any]:
        return self._http.request(
            "POST",
            "/api/v1/developer/webhooks",
            body={"url": url, "events": events},
            idempotent=True,
            idempotency_key=idempotency_key,
        )

    def test(self, webhook_id: str, *, idempotency_key: str | None = None) -> None:
        self._http.request(
            "POST",
            f"/api/v1/developer/webhooks/{_q(webhook_id)}/test",
            idempotent=True,
            idempotency_key=idempotency_key,
        )

    def delete(self, webhook_id: str) -> None:
        self._http.request("DELETE", f"/api/v1/developer/webhooks/{_q(webhook_id)}")


class RostersApi:
    def __init__(self, http: HttpTransport) -> None:
        self._http = http

    def create(
        self,
        customer_id: str,
        roster_input: Mapping[str, Any],
        *,
        idempotency_key: str | None = None,
    ) -> dict[str, Any]:
        return self._http.request(
            "POST",
            "/api/v1/scheduling/rosters",
            query={"customerId": customer_id},
            body=dict(roster_input),
            idempotent=True,
            idempotency_key=idempotency_key,
        )

    def get(self, customer_id: str, roster_id: str) -> dict[str, Any]:
        return self._http.request(
            "GET",
            f"/api/v1/scheduling/rosters/{_q(roster_id)}",
            query={"customerId": customer_id},
        )

    def wait_for_completion(
        self,
        customer_id: str,
        roster_id: str,
        *,
        interval_seconds: float = 1.5,
        timeout_seconds: float = 120.0,
    ) -> dict[str, Any]:
        deadline = time.monotonic() + timeout_seconds
        while True:
            roster = self.get(customer_id, roster_id)
            if roster.get("status") in _TERMINAL_STATUSES:
                return roster
            if time.monotonic() >= deadline:
                raise TimeoutError(f"Timed out waiting for roster {roster_id} (last status: {roster.get('status')}).")
            time.sleep(interval_seconds)

    def publish(self, customer_id: str, roster_id: str, *, idempotency_key: str | None = None) -> dict[str, Any]:
        return self._http.request(
            "POST",
            f"/api/v1/scheduling/rosters/{_q(roster_id)}/publish",
            query={"customerId": customer_id},
            idempotent=True,
            idempotency_key=idempotency_key,
        )

    def check(self, customer_id: str, roster_input: Mapping[str, Any]) -> dict[str, Any]:
        return self._http.request(
            "POST",
            "/api/v1/scheduling/checks",
            query={"customerId": customer_id},
            body=dict(roster_input),
        )

    def find_cover(self, customer_id: str, roster_id: str, *, shift_id: str) -> dict[str, Any]:
        return self._http.request(
            "POST",
            f"/api/v1/scheduling/rosters/{_q(roster_id)}/cover",
            query={"customerId": customer_id},
            body={"shiftId": shift_id},
        )

    def replan(
        self,
        customer_id: str,
        roster_id: str,
        replan_input: Mapping[str, Any],
        *,
        idempotency_key: str | None = None,
    ) -> dict[str, Any]:
        return self._http.request(
            "POST",
            f"/api/v1/scheduling/rosters/{_q(roster_id)}/replans",
            query={"customerId": customer_id},
            body=dict(replan_input),
            idempotent=True,
            idempotency_key=idempotency_key,
        )


class JobsApi:
    """Mode 2 — Work Orders / Maintenance / Field Jobs Scheduling API (`/api/v1/scheduling/jobs/*`)."""

    from_csv = staticmethod(jobs_from_csv)

    def __init__(self, http: HttpTransport) -> None:
        self._http = http

    def create_plan(
        self,
        plan_input: JobPlanInput | Mapping[str, Any],
        *,
        idempotency_key: str | None = None,
        customer_id: str | None = None,
    ) -> JobPlanResult:
        raw = self._http.request(
            "POST",
            "/api/v1/scheduling/jobs/plans",
            query={"customerId": customer_id} if customer_id else None,
            body=_serialize_payload(plan_input),
            idempotent=True,
            idempotency_key=idempotency_key,
        )
        return JobPlanResult.model_validate(raw or {})

    def run_experiment(
        self,
        experiment_input: JobExperimentInput | Mapping[str, Any],
        *,
        idempotency_key: str | None = None,
        customer_id: str | None = None,
    ) -> JobExperimentResult:
        raw = self._http.request(
            "POST",
            "/api/v1/scheduling/jobs/experiments",
            query={"customerId": customer_id} if customer_id else None,
            body=_serialize_payload(experiment_input),
            idempotent=True,
            idempotency_key=idempotency_key,
        )
        return JobExperimentResult.model_validate(raw or {})


class MachinesApi:
    """Mode 3 — Machines / Production Lines / Job-Shop Scheduling API (`/api/v1/scheduling/machines/*`)."""

    from_csv = staticmethod(machines_from_csv)

    def __init__(self, http: HttpTransport) -> None:
        self._http = http

    def create_plan(
        self,
        plan_input: MachinePlanInput | Mapping[str, Any],
        *,
        idempotency_key: str | None = None,
        customer_id: str | None = None,
    ) -> MachinePlanResult:
        raw = self._http.request(
            "POST",
            "/api/v1/scheduling/machines/plans",
            query={"customerId": customer_id} if customer_id else None,
            body=_serialize_payload(plan_input),
            idempotent=True,
            idempotency_key=idempotency_key,
        )
        return MachinePlanResult.model_validate(raw or {})

    def check(
        self,
        plan_input: MachinePlanInput | Mapping[str, Any],
        *,
        customer_id: str | None = None,
    ) -> MachineCheckResult:
        raw = self._http.request(
            "POST",
            "/api/v1/scheduling/machines/checks",
            query={"customerId": customer_id} if customer_id else None,
            body=_serialize_payload(plan_input),
        )
        return MachineCheckResult.model_validate(raw or {})

    def run_experiment(
        self,
        experiment_input: MachineExperimentInput | Mapping[str, Any],
        *,
        idempotency_key: str | None = None,
        customer_id: str | None = None,
    ) -> MachineExperimentResult:
        raw = self._http.request(
            "POST",
            "/api/v1/scheduling/machines/experiments",
            query={"customerId": customer_id} if customer_id else None,
            body=_serialize_payload(experiment_input),
            idempotent=True,
            idempotency_key=idempotency_key,
        )
        return MachineExperimentResult.model_validate(raw or {})


class SetupApi:
    """Jev-First 0-Credit Setup Suggester & Integration Kit API (`/api/v1/scheduling/setup/*`)."""

    def __init__(self, http: HttpTransport) -> None:
        self._http = http

    def suggest(
        self,
        setup_input: SuggestSetupInput | Mapping[str, Any] | None = None,
        *,
        description: str | None = None,
        sample_headers: list[str] | None = None,
        app_module_names: list[str] | None = None,
        target_language: str | None = None,
        time_zone: str | None = None,
        customer_id: str | None = None,
    ) -> SuggestSetupResult:
        if setup_input is not None:
            body = _serialize_payload(setup_input)
        else:
            model = SuggestSetupInput(
                description=description,
                sample_headers=sample_headers,
                app_module_names=app_module_names,
                target_language=target_language,  # type: ignore[arg-type]
                time_zone=time_zone,
            )
            body = model.to_api_dict()

        raw = self._http.request(
            "POST",
            "/api/v1/scheduling/setup/suggest",
            query={"customerId": customer_id} if customer_id else None,
            body=body,
        )
        return SuggestSetupResult.model_validate(raw or {})


class StaffApi:
    def __init__(self, http: HttpTransport) -> None:
        self._http = http

    def list_shifts(
        self, customer_id: str, *, from_iso: str, to_iso: str, cursor: str | None = None, limit: int | None = None
    ) -> dict[str, Any]:
        return self._http.request(
            "GET",
            "/api/v1/scheduling/shifts",
            query={"customerId": customer_id, "from": from_iso, "to": to_iso, "cursor": cursor, "limit": limit},
        )

    def list_requests(
        self, customer_id: str, *, status: str | None = None, cursor: str | None = None, limit: int | None = None
    ) -> dict[str, Any]:
        return self._http.request(
            "GET",
            "/api/v1/scheduling/requests",
            query={"customerId": customer_id, "status": status, "cursor": cursor, "limit": limit},
        )

    def decide_request(
        self,
        customer_id: str,
        request_id: str,
        *,
        decision: str,
        note: str | None = None,
        idempotency_key: str | None = None,
    ) -> dict[str, Any]:
        body: dict[str, Any] = {"decision": decision}
        if note is not None:
            body["note"] = note
        return self._http.request(
            "POST",
            f"/api/v1/scheduling/requests/{_q(request_id)}/decision",
            query={"customerId": customer_id},
            body=body,
            idempotent=True,
            idempotency_key=idempotency_key,
        )


class SchedulingLabApi:
    """Workspace Scheduling Lab: CSV/Records/DataFrame Dataset Import & What-If Experiments."""

    def __init__(self, http: HttpTransport) -> None:
        self._http = http

    def import_dataset(self, workspace_id: str, payload: Mapping[str, Any]) -> dict[str, Any]:
        return self._http.request(
            "POST",
            f"/api/v1/workspaces/{_q(workspace_id)}/scheduling/datasets",
            body=dict(payload),
        )

    def import_records(
        self,
        workspace_id: str,
        *,
        name: str,
        site_id: str,
        time_zone: str,
        window_starts_at: str,
        window_ends_at: str,
        employees: Iterable[Mapping[str, Any]],
        shifts: Iterable[Mapping[str, Any]],
        absences: Iterable[Mapping[str, Any]] | None = None,
        rules: Mapping[str, Any] | None = None,
        dry_run: bool = False,
        description: str | None = None,
    ) -> dict[str, Any]:
        body: dict[str, Any] = {
            "name": name,
            "siteId": site_id,
            "timeZone": time_zone,
            "windowStartsAt": window_starts_at,
            "windowEndsAt": window_ends_at,
            "employeesCsv": records_to_csv(employees),
            "shiftsCsv": records_to_csv(shifts),
            "dryRun": dry_run,
        }
        if absences is not None:
            body["absencesCsv"] = records_to_csv(absences)
        if rules is not None:
            body["rules"] = dict(rules)
        if description is not None:
            body["description"] = description
        return self.import_dataset(workspace_id, body)

    def import_csv_files(
        self,
        workspace_id: str,
        *,
        name: str,
        site_id: str,
        time_zone: str,
        window_starts_at: str,
        window_ends_at: str,
        employees_path: str | Path,
        shifts_path: str | Path,
        absences_path: str | Path | None = None,
        rules: Mapping[str, Any] | None = None,
        dry_run: bool = False,
    ) -> dict[str, Any]:
        body: dict[str, Any] = {
            "name": name,
            "siteId": site_id,
            "timeZone": time_zone,
            "windowStartsAt": window_starts_at,
            "windowEndsAt": window_ends_at,
            "employeesCsv": load_csv_file(employees_path),
            "shiftsCsv": load_csv_file(shifts_path),
            "dryRun": dry_run,
        }
        if absences_path is not None:
            body["absencesCsv"] = load_csv_file(absences_path)
        if rules is not None:
            body["rules"] = dict(rules)
        return self.import_dataset(workspace_id, body)

    def import_dataframes(
        self,
        workspace_id: str,
        *,
        name: str,
        site_id: str,
        time_zone: str,
        window_starts_at: str,
        window_ends_at: str,
        employees_df: Any,
        shifts_df: Any,
        absences_df: Any | None = None,
        rules: Mapping[str, Any] | None = None,
        dry_run: bool = False,
    ) -> dict[str, Any]:
        body: dict[str, Any] = {
            "name": name,
            "siteId": site_id,
            "timeZone": time_zone,
            "windowStartsAt": window_starts_at,
            "windowEndsAt": window_ends_at,
            "employeesCsv": dataframe_to_csv(employees_df),
            "shiftsCsv": dataframe_to_csv(shifts_df),
            "dryRun": dry_run,
        }
        if absences_df is not None:
            body["absencesCsv"] = dataframe_to_csv(absences_df)
        if rules is not None:
            body["rules"] = dict(rules)
        return self.import_dataset(workspace_id, body)

    def list_datasets(self, workspace_id: str, *, page: int = 1, page_size: int = 20) -> dict[str, Any]:
        return self._http.request(
            "GET",
            f"/api/v1/workspaces/{_q(workspace_id)}/scheduling/datasets",
            query={"page": page, "pageSize": page_size},
        )

    def delete_dataset(self, workspace_id: str, dataset_id: str) -> dict[str, Any]:
        return self._http.request(
            "DELETE",
            f"/api/v1/workspaces/{_q(workspace_id)}/scheduling/datasets/{_q(dataset_id)}",
        )

    def start_experiment(self, workspace_id: str, payload: Mapping[str, Any]) -> dict[str, Any]:
        return self._http.request(
            "POST",
            f"/api/v1/workspaces/{_q(workspace_id)}/scheduling/experiments",
            body=dict(payload),
        )

    def list_experiments(self, workspace_id: str, *, page: int = 1, page_size: int = 20) -> dict[str, Any]:
        return self._http.request(
            "GET",
            f"/api/v1/workspaces/{_q(workspace_id)}/scheduling/experiments",
            query={"page": page, "pageSize": page_size},
        )

    def get_experiment(self, workspace_id: str, experiment_id: str) -> dict[str, Any]:
        return self._http.request(
            "GET",
            f"/api/v1/workspaces/{_q(workspace_id)}/scheduling/experiments/{_q(experiment_id)}",
        )

    def wait_for_experiment(
        self,
        workspace_id: str,
        experiment_id: str,
        *,
        interval_seconds: float = 1.5,
        timeout_seconds: float = 120.0,
    ) -> dict[str, Any]:
        deadline = time.monotonic() + timeout_seconds
        while True:
            exp = self.get_experiment(workspace_id, experiment_id)
            if exp.get("status") in _TERMINAL_STATUSES:
                return exp
            if time.monotonic() >= deadline:
                raise TimeoutError(f"Timed out waiting for experiment {experiment_id} (last status: {exp.get('status')}).")
            time.sleep(interval_seconds)

    def translate_what_if(self, workspace_id: str, payload: Mapping[str, Any]) -> dict[str, Any]:
        return self._http.request(
            "POST",
            f"/api/v1/workspaces/{_q(workspace_id)}/scheduling/experiments/translate-what-if",
            body=dict(payload),
        )

    def promote_scenario(
        self,
        workspace_id: str,
        experiment_id: str,
        scenario_id: str,
        payload: Mapping[str, Any] | None = None,
    ) -> dict[str, Any]:
        return self._http.request(
            "POST",
            f"/api/v1/workspaces/{_q(workspace_id)}/scheduling/experiments/{_q(experiment_id)}/scenarios/{_q(scenario_id)}/promote",
            body=dict(payload or {}),
        )


def _serialize_payload(payload: TraceSourceModel | Mapping[str, Any]) -> dict[str, Any]:
    if isinstance(payload, TraceSourceModel):
        return payload.to_api_dict()
    if hasattr(payload, "model_dump"):
        return payload.model_dump(by_alias=True, exclude_none=True)  # type: ignore[union-attr]
    return dict(payload)


def _q(value: str) -> str:
    return urllib.parse.quote(value, safe="")
