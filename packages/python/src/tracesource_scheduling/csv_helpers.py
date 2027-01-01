from __future__ import annotations

import csv
import io
import re
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterable, Mapping

from .models import (
    JobAssetBlackoutInput,
    JobPlanInput,
    JobPlanningRulesInput,
    JobPlanningWindow,
    JobSite,
    JobTechnicianInput,
    JobWorkOrderInput,
    MachineBlackout,
    MachineChangeoverRuleInput,
    MachineJobInput,
    MachineOperationInput,
    MachineOperatorInput,
    MachinePlanInput,
    MachinePlanningWindow,
    MachineResourceInput,
    MachineSchedulingRulesInput,
    MachineSolverOptionsInput,
    MachineTimeWindow,
    SchedulingSkillInput,
    SolverOptionsInput,
)

CsvInput = str | Path | Any

_WEEKDAY_MAP = {
    "MON": 0,
    "MONDAY": 0,
    "TUE": 1,
    "TUES": 1,
    "TUESDAY": 1,
    "WED": 2,
    "WEDNESDAY": 2,
    "THU": 3,
    "THUR": 3,
    "THURS": 3,
    "THURSDAY": 3,
    "FRI": 4,
    "FRIDAY": 4,
    "SAT": 5,
    "SATURDAY": 5,
    "SUN": 6,
    "SUNDAY": 6,
}

_DEFAULT_WORK_ORDER_HOURS = 2.0


def records_to_csv(records: Iterable[Mapping[str, Any]]) -> str:
    """Serializes an iterable of dicts (e.g. staff, shifts, or absences) into RFC-4180 CSV."""
    rows = list(records)
    if not rows:
        return ""
    headers: list[str] = []
    seen: set[str] = set()
    for row in rows:
        for key in row.keys():
            if key not in seen:
                seen.add(key)
                headers.append(str(key))

    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=headers, extrasaction="ignore", lineterminator="\n")
    writer.writeheader()
    for row in rows:
        formatted = {}
        for h in headers:
            val = row.get(h)
            if isinstance(val, (list, tuple, set)):
                formatted[h] = ";".join(str(v) for v in val)
            elif isinstance(val, bool):
                formatted[h] = "true" if val else "false"
            elif val is None:
                formatted[h] = ""
            else:
                formatted[h] = str(val)
        writer.writerow(formatted)
    return buf.getvalue()


def load_csv_file(path: str | Path) -> str:
    """Reads a UTF-8 CSV file from disk for dataset validation or sandbox import."""
    return Path(path).read_text(encoding="utf-8")


def dataframe_to_csv(frame: Any) -> str:
    """Converts a Pandas or Polars DataFrame (duck-typed, zero hard dependency) into CSV."""
    if hasattr(frame, "to_csv"):
        try:
            return frame.to_csv(index=False)
        except TypeError:
            return frame.to_csv()
    if hasattr(frame, "write_csv"):
        return frame.write_csv()
    raise TypeError("Expected a DataFrame supporting to_csv() or write_csv().")


def jobs_from_csv(
    technicians_csv: CsvInput,
    work_orders_csv: CsvInput,
    blackouts_csv: CsvInput | None = None,
    *,
    site_id: str = "site-default",
    time_zone: str = "UTC",
    window_starts_at: str | None = None,
    window_ends_at: str | None = None,
    dates: list[str] | None = None,
    run_id: str | None = None,
    default_daily_capacity_hours: float = 8.0,
    working_weekdays: list[str] | None = None,
    respect_asset_availability: bool = True,
    rules: JobPlanningRulesInput | Mapping[str, Any] | None = None,
    solver_options: SolverOptionsInput | Mapping[str, Any] | None = None,
) -> JobPlanInput:
    """Build a validated Mode 2 `JobPlanInput` from CSV text, file `Path`s, DataFrames, or dicts."""
    tech_rows = _read_table(technicians_csv)
    wo_rows = _read_table(work_orders_csv)
    blackout_rows = _read_table(blackouts_csv) if blackouts_csv is not None else []

    if not tech_rows:
        raise ValueError("technicians_csv must contain at least one technician row.")
    if not wo_rows:
        raise ValueError("work_orders_csv must contain at least one work order row.")

    resolved_dates = _resolve_job_dates(dates, window_starts_at, window_ends_at, tech_rows, wo_rows)
    resolved_starts_at = window_starts_at or f"{resolved_dates[0]}T00:00:00Z"
    if window_ends_at:
        resolved_ends_at = window_ends_at
    else:
        last_day = date.fromisoformat(resolved_dates[-1]) + timedelta(days=1)
        resolved_ends_at = f"{last_day.isoformat()}T00:00:00Z"

    weekdays = working_weekdays if working_weekdays is not None else ["MON", "TUE", "WED", "THU", "FRI"]
    allowed_weekday_nums = {_WEEKDAY_MAP[d.strip().upper()] for d in weekdays if d.strip().upper() in _WEEKDAY_MAP}
    default_working_dates = [
        d for d in resolved_dates if not allowed_weekday_nums or date.fromisoformat(d).weekday() in allowed_weekday_nums
    ] or list(resolved_dates)

    technicians: list[JobTechnicianInput] = []
    for idx, row in enumerate(tech_rows, start=2):
        tech_id = _cell(row, "id", "technicianId", "technician_id", "staffId", "staff_id")
        if not tech_id:
            raise ValueError(f"technicians_csv row {idx}: missing technician id.")
        display_name = _cell(row, "displayName", "display_name", "name", "fullName") or tech_id
        tech_site = _cell(row, "siteId", "site_id", "site") or site_id
        skills = _parse_skills(_cell(row, "skills", "skillIds", "skill_ids", "certifications"))
        daily_cap = _parse_float(
            _cell(row, "dailyCapacityHours", "daily_capacity_hours", "capacityHours", "dailyHours"),
            default=default_daily_capacity_hours,
        )
        raw_dates = _split_tokens(_cell(row, "workingDates", "working_dates"))
        working_dates = raw_dates if raw_dates else list(default_working_dates)
        hourly_cost = _parse_optional_float(_cell(row, "hourlyCost", "hourly_cost", "cost"))
        tags = _split_tokens(_cell(row, "tags", "attributes"))
        technicians.append(
            JobTechnicianInput(
                id=tech_id,
                display_name=display_name,
                site_id=tech_site,
                skills=skills,
                daily_capacity_hours=daily_cap,
                working_dates=working_dates,
                hourly_cost=hourly_cost,
                tags=tags,
            )
        )

    work_orders: list[JobWorkOrderInput] = []
    for idx, row in enumerate(wo_rows, start=2):
        wo_id = _cell(row, "id", "workOrderId", "work_order_id", "jobId", "job_id")
        if not wo_id:
            raise ValueError(f"work_orders_csv row {idx}: missing work order id.")
        reference = _cell(row, "reference", "ref", "code", "title") or wo_id
        raw_duration = _cell(row, "durationHours", "duration_hours", "estimatedHours", "estimated_hours", "hours")
        duration_assumed = raw_duration is None
        duration_hours = _DEFAULT_WORK_ORDER_HOURS if raw_duration is None else _parse_float(raw_duration, default=_DEFAULT_WORK_ORDER_HOURS)
        raw_assumed = _cell(row, "durationAssumed", "duration_assumed")
        if raw_assumed is not None:
            duration_assumed = _parse_bool(raw_assumed)
        work_orders.append(
            JobWorkOrderInput(
                id=wo_id,
                reference=reference,
                asset_id=_cell(row, "assetId", "asset_id", "asset"),
                site_id=_cell(row, "siteId", "site_id", "site") or site_id,
                work_type=_cell(row, "workType", "work_type", "type"),
                priority=_cell(row, "priority"),
                duration_hours=duration_hours,
                duration_assumed=duration_assumed,
                due_date=_cell(row, "dueDate", "due_date", "due"),
                required_skill_ids=_split_tokens(
                    _cell(row, "requiredSkillIds", "required_skill_ids", "requiredSkills", "skills", "skillIds")
                ),
                lifecycle=_cell(row, "lifecycle", "status") or "draft",
            )
        )

    blackouts_by_asset: dict[str, dict[str, Any]] = {}
    for idx, row in enumerate(blackout_rows, start=2):
        asset_id = _cell(row, "assetId", "asset_id", "asset")
        if not asset_id:
            raise ValueError(f"blackouts_csv row {idx}: missing assetId.")
        row_dates = _split_tokens(_cell(row, "dates", "date", "blackoutDates", "blackout_dates"))
        if not row_dates:
            raise ValueError(f"blackouts_csv row {idx}: missing blackout date(s) for asset '{asset_id}'.")
        reason = _cell(row, "reason", "note")
        entry = blackouts_by_asset.setdefault(asset_id, {"dates": [], "reason": reason})
        for d in row_dates:
            if d not in entry["dates"]:
                entry["dates"].append(d)
        if not entry["reason"] and reason:
            entry["reason"] = reason

    asset_blackouts = [
        JobAssetBlackoutInput(asset_id=aid, dates=sorted(info["dates"]), reason=info["reason"])
        for aid, info in blackouts_by_asset.items()
    ]

    if isinstance(rules, JobPlanningRulesInput):
        resolved_rules = rules
    elif isinstance(rules, Mapping):
        resolved_rules = JobPlanningRulesInput.model_validate(dict(rules))
    else:
        resolved_rules = JobPlanningRulesInput(
            default_daily_capacity_hours=default_daily_capacity_hours,
            working_weekdays=weekdays,
            respect_asset_availability=respect_asset_availability,
        )

    resolved_solver = (
        solver_options
        if isinstance(solver_options, SolverOptionsInput) or solver_options is None
        else SolverOptionsInput.model_validate(dict(solver_options))
    )

    return JobPlanInput(
        run_id=run_id,
        window=JobPlanningWindow(starts_at=resolved_starts_at, ends_at=resolved_ends_at, dates=resolved_dates),
        site=JobSite(id=site_id, time_zone=time_zone),
        technicians=technicians,
        work_orders=work_orders,
        asset_blackouts=asset_blackouts,
        rules=resolved_rules,
        solver_options=resolved_solver,
    )


def machines_from_csv(
    machines_csv: CsvInput,
    operations_csv: CsvInput,
    changeovers_csv: CsvInput | None = None,
    operators_csv: CsvInput | None = None,
    *,
    site_id: str | None = None,
    time_zone: str = "UTC",
    window_starts_at: str | None = None,
    window_ends_at: str | None = None,
    default_changeover_minutes: int = 0,
    trade_off_profile: str = "balanced",
    run_id: str | None = None,
    workspace_id: str | None = None,
    rules: MachineSchedulingRulesInput | Mapping[str, Any] | None = None,
    solver_options: MachineSolverOptionsInput | Mapping[str, Any] | None = None,
) -> MachinePlanInput:
    """Build a validated Mode 3 `MachinePlanInput` from CSV text, file `Path`s, DataFrames, or dicts."""
    machine_rows = _read_table(machines_csv)
    op_rows = _read_table(operations_csv)
    changeover_rows = _read_table(changeovers_csv) if changeovers_csv is not None else []
    operator_rows = _read_table(operators_csv) if operators_csv is not None else []

    if not machine_rows:
        raise ValueError("machines_csv must contain at least one machine row.")
    if not op_rows:
        raise ValueError("operations_csv must contain at least one operation row.")

    machines: list[MachineResourceInput] = []
    for idx, row in enumerate(machine_rows, start=2):
        machine_id = _cell(row, "id", "machineId", "machine_id", "lineId", "line_id", "resourceId")
        if not machine_id:
            raise ValueError(f"machines_csv row {idx}: missing machine id.")
        name = _cell(row, "name", "displayName", "display_name") or machine_id
        op_from = _cell(row, "operatingFrom", "operating_from", "availableFrom", "available_from")
        op_until = _cell(row, "operatingUntil", "operating_until", "availableUntil", "available_until")
        operating_windows = [MachineTimeWindow(starts_at=op_from, ends_at=op_until)] if op_from and op_until else []
        blk_start = _cell(row, "blackoutStart", "blackout_start")
        blk_end = _cell(row, "blackoutEnd", "blackout_end")
        blk_reason = _cell(row, "blackoutReason", "blackout_reason")
        blackouts = (
            [MachineBlackout(starts_at=blk_start, ends_at=blk_end, reason=blk_reason)]
            if blk_start and blk_end
            else []
        )
        capabilities = _split_tokens(_cell(row, "capabilities", "capabilityIds", "capability_ids", "skills"))
        if not capabilities:
            raise ValueError(f"machines_csv row {idx}: machine '{machine_id}' must declare at least one capability.")
        machines.append(
            MachineResourceInput(
                id=machine_id,
                name=name,
                capabilities=capabilities,
                site_id=_cell(row, "siteId", "site_id", "site") or site_id,
                hourly_cost=_parse_optional_float(_cell(row, "hourlyCost", "hourly_cost", "cost")),
                required_operator_skills=_split_tokens(
                    _cell(row, "requiredOperatorSkills", "required_operator_skills", "operatorSkills")
                ),
                operating_windows=operating_windows,
                blackouts=blackouts,
            )
        )

    machine_caps_by_id = {m.id: m.capabilities for m in machines}
    all_caps = sorted({cap for m in machines for cap in m.capabilities})

    jobs_by_id: dict[str, dict[str, Any]] = {}
    job_order: list[str] = []
    inferred_timestamps: list[str] = []
    for idx, row in enumerate(op_rows, start=2):
        op_id = _cell(row, "id", "operationId", "operation_id", "opId", "taskId")
        if not op_id:
            raise ValueError(f"operations_csv row {idx}: missing operation id.")
        raw_mins = _cell(row, "durationMinutes", "duration_minutes", "minutes", "runMinutes")
        if raw_mins is not None:
            duration_minutes = _parse_int(raw_mins, default=60)
        else:
            raw_hours = _cell(row, "durationHours", "duration_hours", "hours")
            if raw_hours is None:
                raise ValueError(f"operations_csv row {idx}: missing durationMinutes (or durationHours) for '{op_id}'.")
            duration_minutes = max(1, int(round(_parse_float(raw_hours, default=1.0) * 60)))

        job_id = _cell(row, "jobId", "job_id", "orderId", "order_id", "batchId") or op_id
        job_ref = _cell(row, "jobReference", "job_reference", "reference", "ref", "code") or job_id
        release_at = _cell(row, "releaseAt", "release_at", "earliestStart", "earliest_start")
        due_at = _cell(row, "dueAt", "due_at", "deadline")
        pinned_starts_at = _cell(row, "pinnedStartsAt", "pinned_starts_at", "scheduledStartsAt", "startsAt", "starts_at")
        priority = _cell(row, "priority")

        for ts in (release_at, due_at, pinned_starts_at):
            if ts:
                inferred_timestamps.append(ts)

        if job_id not in jobs_by_id:
            job_order.append(job_id)
            jobs_by_id[job_id] = {
                "id": job_id,
                "reference": job_ref,
                "priority": priority or "normal",
                "release_at": release_at,
                "due_at": due_at,
                "operations": [],
            }
        else:
            job_meta = jobs_by_id[job_id]
            if priority and job_meta["priority"] == "normal":
                job_meta["priority"] = priority
            if release_at and not job_meta["release_at"]:
                job_meta["release_at"] = release_at
            if due_at and not job_meta["due_at"]:
                job_meta["due_at"] = due_at

        allowed_machine_ids = _split_tokens(
            _cell(row, "allowedMachineIds", "allowed_machine_ids", "eligibleMachineIds", "machines", "machineIds")
        )
        capabilities = _split_tokens(
            _cell(row, "requiredCapability", "required_capability", "requiredCapabilities", "capability")
        )
        req_cap = capabilities[0] if capabilities else None
        if not req_cap and allowed_machine_ids:
            for mid in allowed_machine_ids:
                if machine_caps_by_id.get(mid):
                    req_cap = machine_caps_by_id[mid][0]
                    break
        if not req_cap and len(all_caps) == 1:
            req_cap = all_caps[0]
        if not req_cap:
            raise ValueError(f"operations_csv row {idx}: operation '{op_id}' is missing requiredCapability.")
        jobs_by_id[job_id]["operations"].append(
            MachineOperationInput(
                id=op_id,
                name=_cell(row, "name", "operationName", "operation_name", "title") or op_id,
                required_capability=req_cap,
                duration_minutes=duration_minutes,
                setup_group=_cell(
                    row, "setupGroup", "setup_group", "setupFamily", "setup_family", "productFamily", "family"
                ),
                predecessor_operation_ids=_split_tokens(
                    _cell(row, "predecessorOperationIds", "predecessor_operation_ids", "predecessors", "dependsOn", "depends_on")
                ),
                allowed_machine_ids=allowed_machine_ids,
                required_operator_skill_ids=_split_tokens(
                    _cell(row, "requiredOperatorSkillIds", "required_operator_skill_ids", "requiredOperatorSkills", "operatorSkills")
                ),
                pinned_machine_id=_cell(row, "pinnedMachineId", "pinned_machine_id", "assignedMachineId"),
                pinned_starts_at=pinned_starts_at,
            )
        )

    jobs = [MachineJobInput(**jobs_by_id[jid]) for jid in job_order]

    changeover_rules: list[MachineChangeoverRuleInput] = []
    for idx, row in enumerate(changeover_rows, start=2):
        from_group = _cell(row, "fromSetupGroup", "from_setup_group", "fromFamily", "from_family", "from")
        to_group = _cell(row, "toSetupGroup", "to_setup_group", "toFamily", "to_family", "to")
        if not from_group or not to_group:
            raise ValueError(f"changeovers_csv row {idx}: both fromSetupGroup and toSetupGroup are required.")
        raw_mins = _cell(row, "minutes", "durationMinutes", "duration_minutes", "setupMinutes", "setup_minutes")
        if raw_mins is None:
            raise ValueError(f"changeovers_csv row {idx}: missing minutes.")
        changeover_rules.append(
            MachineChangeoverRuleInput(
                machine_id=_cell(row, "machineId", "machine_id"),
                from_setup_group=from_group,
                to_setup_group=to_group,
                minutes=_parse_int(raw_mins, default=0),
            )
        )

    operators: list[MachineOperatorInput] = []
    for idx, row in enumerate(operator_rows, start=2):
        op_id = _cell(row, "id", "operatorId", "operator_id", "staffId", "employeeId")
        if not op_id:
            raise ValueError(f"operators_csv row {idx}: missing operator id.")
        avail_from = _cell(row, "availableFrom", "available_from")
        avail_until = _cell(row, "availableUntil", "available_until")
        available_windows = [MachineTimeWindow(starts_at=avail_from, ends_at=avail_until)] if avail_from and avail_until else []
        operators.append(
            MachineOperatorInput(
                id=op_id,
                name=_cell(row, "name", "displayName", "display_name") or op_id,
                skill_ids=_split_tokens(_cell(row, "skillIds", "skill_ids", "skills", "certifications")),
                site_id=_cell(row, "siteId", "site_id", "site") or site_id,
                available_windows=available_windows,
            )
        )

    resolved_starts_at, resolved_ends_at = _resolve_machine_window(window_starts_at, window_ends_at, inferred_timestamps)
    resolved_rules = (
        rules
        if isinstance(rules, MachineSchedulingRulesInput)
        else MachineSchedulingRulesInput.model_validate(dict(rules))
        if rules is not None
        else MachineSchedulingRulesInput()
    )
    resolved_solver = (
        solver_options
        if isinstance(solver_options, MachineSolverOptionsInput) or solver_options is None
        else MachineSolverOptionsInput.model_validate(dict(solver_options))
    )

    return MachinePlanInput(
        run_id=run_id,
        workspace_id=workspace_id,
        window=MachinePlanningWindow(
            starts_at=resolved_starts_at,
            ends_at=resolved_ends_at,
            time_zone=time_zone,
        ),
        machines=machines,
        jobs=jobs,
        operators=operators,
        changeover_rules=changeover_rules,
        default_changeover_minutes=default_changeover_minutes,
        rules=resolved_rules,
        trade_off_profile=trade_off_profile,
        solver_options=resolved_solver,
    )


# ── Internal CSV Parsing Helpers ─────────────────────────────────────────────────────────────


def _coerce_csv_text(source: CsvInput) -> str:
    if isinstance(source, Path):
        return load_csv_file(source)
    if isinstance(source, str):
        return source
    if hasattr(source, "to_csv") or hasattr(source, "write_csv"):
        return dataframe_to_csv(source)
    if isinstance(source, Iterable):
        return records_to_csv(source)
    raise TypeError(f"Unsupported CSV input type: {type(source).__name__}")


def _read_table(source: CsvInput) -> list[dict[str, str]]:
    text = _coerce_csv_text(source).lstrip("\ufeff")
    if not text.strip():
        return []
    reader = csv.DictReader(io.StringIO(text))
    rows: list[dict[str, str]] = []
    for raw_row in reader:
        if not raw_row:
            continue
        cleaned: dict[str, str] = {}
        has_value = False
        for k, v in raw_row.items():
            if k is None:
                continue
            key = k.strip()
            val = (v or "").strip()
            if key:
                cleaned[key.lower()] = val
                if val:
                    has_value = True
        if has_value:
            rows.append(cleaned)
    return rows


def _cell(row: Mapping[str, str], *aliases: str) -> str | None:
    for alias in aliases:
        value = row.get(alias.lower())
        if value:
            return value
    return None


def _split_tokens(raw: str | None) -> list[str]:
    if not raw:
        return []
    parts = [p.strip() for p in re.split(r"[;|,]", raw) if p.strip()]
    seen: set[str] = set()
    out: list[str] = []
    for p in parts:
        if p not in seen:
            seen.add(p)
            out.append(p)
    return out


def _parse_skills(raw: str | None) -> list[SchedulingSkillInput]:
    skills: list[SchedulingSkillInput] = []
    for token in _split_tokens(raw):
        if "@" in token:
            skill_id, valid_until = token.split("@", 1)
            skills.append(SchedulingSkillInput(id=skill_id.strip(), valid_until=valid_until.strip() or None))
        else:
            skills.append(SchedulingSkillInput(id=token))
    return skills


def _parse_bool(raw: str | None) -> bool:
    return (raw or "").strip().lower() in {"true", "yes", "1"}


def _parse_float(raw: str | None, *, default: float) -> float:
    if raw is None or not raw.strip():
        return default
    return float(raw.strip())


def _parse_optional_float(raw: str | None) -> float | None:
    if raw is None or not raw.strip():
        return None
    return float(raw.strip())


def _parse_int(raw: str | None, *, default: int) -> int:
    if raw is None or not raw.strip():
        return default
    return int(float(raw.strip()))


def _parse_iso_date(raw: str) -> date:
    text = raw.strip()
    if "T" in text:
        return datetime.fromisoformat(text.replace("Z", "+00:00")).date()
    return date.fromisoformat(text[:10])


def _resolve_job_dates(
    dates: list[str] | None,
    window_starts_at: str | None,
    window_ends_at: str | None,
    tech_rows: list[dict[str, str]],
    wo_rows: list[dict[str, str]],
) -> list[str]:
    if dates:
        return sorted(dict.fromkeys(dates))

    if window_starts_at and window_ends_at:
        start_d = _parse_iso_date(window_starts_at)
        end_d = _parse_iso_date(window_ends_at)
        if end_d <= start_d:
            return [start_d.isoformat()]
        days: list[str] = []
        cursor = start_d
        while cursor < end_d:
            days.append(cursor.isoformat())
            cursor += timedelta(days=1)
        return days

    discovered: set[date] = set()
    for row in tech_rows:
        for tok in _split_tokens(_cell(row, "workingDates", "working_dates")):
            try:
                discovered.add(_parse_iso_date(tok))
            except ValueError:
                continue
    for row in wo_rows:
        raw_due = _cell(row, "dueDate", "due_date", "due")
        if raw_due:
            try:
                discovered.add(_parse_iso_date(raw_due))
            except ValueError:
                continue

    if discovered:
        first_d = min(discovered)
        last_d = max(discovered)
        span = max((last_d - first_d).days + 1, 1)
        return [(first_d + timedelta(days=offset)).isoformat() for offset in range(span)]

    today = datetime.now(timezone.utc).date()
    return [(today + timedelta(days=offset)).isoformat() for offset in range(5)]


def _resolve_machine_window(
    window_starts_at: str | None,
    window_ends_at: str | None,
    inferred_timestamps: list[str],
) -> tuple[str, str]:
    if window_starts_at and window_ends_at:
        return window_starts_at, window_ends_at

    parsed: list[datetime] = []
    for raw in inferred_timestamps:
        try:
            dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            parsed.append(dt.astimezone(timezone.utc))
        except ValueError:
            continue

    if parsed:
        start_dt = min(parsed)
        end_dt = max(parsed)
        if end_dt <= start_dt:
            end_dt = start_dt + timedelta(hours=8)
        start_iso = window_starts_at or start_dt.strftime("%Y-%m-%dT%H:%M:%SZ")
        end_iso = window_ends_at or end_dt.strftime("%Y-%m-%dT%H:%M:%SZ")
        return start_iso, end_iso

    now_day = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    return (
        window_starts_at or now_day.strftime("%Y-%m-%dT%H:%M:%SZ"),
        window_ends_at or (now_day + timedelta(days=1)).strftime("%Y-%m-%dT%H:%M:%SZ"),
    )
