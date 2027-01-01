from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator
from pydantic.alias_generators import to_camel

SchedulingMode = Literal["rosters", "jobs", "machines", "hybrid"]
SetupTargetLanguage = Literal["typescript", "python", "curl", "csharp"]
TradeOffProfile = Literal["balanced", "fairer", "cheaper"]
MachineTradeOffProfile = Literal["balanced", "fastest", "min_changeover", "on_time", "cheapest"]


class TraceSourceModel(BaseModel):
    """Base Pydantic v2 model with automatic camelCase JSON aliases & forward-compatible extras."""

    model_config = ConfigDict(
        alias_generator=to_camel,
        populate_by_name=True,
        extra="allow",
    )

    def to_api_dict(self) -> dict[str, Any]:
        """Serialize to the camelCase JSON payload expected by TraceSource Api."""
        return self.model_dump(by_alias=True, exclude_none=True)

    def __getitem__(self, key: str) -> Any:
        if key in type(self).model_fields:
            return getattr(self, key)
        for field_name, field_info in type(self).model_fields.items():
            if field_info.alias == key:
                return getattr(self, field_name)
        if self.model_extra and key in self.model_extra:
            return self.model_extra[key]
        raise KeyError(key)

    def get(self, key: str, default: Any = None) -> Any:
        try:
            return self[key]
        except KeyError:
            return default

    def __contains__(self, key: object) -> bool:
        if not isinstance(key, str):
            return False
        if key in type(self).model_fields:
            return True
        for field_info in type(self).model_fields.values():
            if field_info.alias == key:
                return True
        return bool(self.model_extra and key in self.model_extra)


# ── Shared Universal Scheduling Models ───────────────────────────────────────────────────────


class TimeSpan(TraceSourceModel):
    starts_at: str
    ends_at: str


class Score(TraceSourceModel):
    hard: int = 0
    soft: int = 0
    feasible: bool = True


class SchedulingSkillInput(TraceSourceModel):
    id: str
    valid_from: str | None = None
    valid_until: str | None = None


class ConstraintSettingInput(TraceSourceModel):
    id: str
    enabled: bool = True
    weight: int | None = None


class SchedulingConstraintsInput(TraceSourceModel):
    hard: list[ConstraintSettingInput] = Field(default_factory=list)
    soft: list[ConstraintSettingInput] = Field(default_factory=list)


class SolverOptionsInput(TraceSourceModel):
    random_seed: int = 0
    unimproved_step_count_limit: int | None = None
    step_count_limit: int | None = None
    max_seconds_spent: int | None = None
    portfolio_seeds: int | None = None
    trade_off_profile: str | None = None


class ConstraintExplanation(TraceSourceModel):
    constraint_id: str
    constraint_name: str
    level: str
    weight: int
    match_count: int
    score: Score
    sample_matches: list[str] = Field(default_factory=list)


class JustifiedDeferral(TraceSourceModel):
    code: str
    summary: str
    blocking_factors: list[str] = Field(default_factory=list)
    actionable_hint: str


# ── Mode 2: Jobs / Work Orders / Field Maintenance ───────────────────────────────────────────


class JobPlanningWindow(TraceSourceModel):
    starts_at: str | None = None
    ends_at: str | None = None
    dates: list[str] = Field(default_factory=list)


class JobSite(TraceSourceModel):
    id: str
    time_zone: str = "UTC"


class JobTechnicianInput(TraceSourceModel):
    id: str
    display_name: str = ""
    site_id: str | None = None
    skills: list[SchedulingSkillInput] = Field(default_factory=list)
    daily_capacity_hours: float = 8.0
    working_dates: list[str] = Field(default_factory=list)
    hourly_cost: float | None = None
    tags: list[str] = Field(default_factory=list)


class JobWorkOrderInput(TraceSourceModel):
    id: str
    reference: str = ""
    asset_id: str | None = None
    site_id: str | None = None
    work_type: str | None = None
    priority: str | None = None
    duration_hours: float
    duration_assumed: bool = False
    due_date: str | None = None
    required_skill_ids: list[str] = Field(default_factory=list)
    lifecycle: str = "draft"


class JobExistingAssignmentInput(TraceSourceModel):
    work_order_id: str
    technician_id: str | None = None
    scheduled_date: str | None = None
    lifecycle: str = "scheduled"
    pinned: bool = False
    duration_hours: float | None = None


class JobAssetBlackoutInput(TraceSourceModel):
    asset_id: str
    dates: list[str] = Field(default_factory=list)
    reason: str | None = None


class JobPlanningRulesInput(TraceSourceModel):
    default_daily_capacity_hours: float = 8.0
    working_weekdays: list[str] = Field(default_factory=list)
    respect_asset_availability: bool = True


class JobPlanInput(TraceSourceModel):
    run_id: str | None = None
    workspace_id: str | None = None
    app_id: str | None = None
    snapshot_version: int | None = None
    window: JobPlanningWindow
    site: JobSite
    technicians: list[JobTechnicianInput] = Field(default_factory=list)
    work_orders: list[JobWorkOrderInput] = Field(default_factory=list)
    existing_assignments: list[JobExistingAssignmentInput] = Field(default_factory=list)
    asset_blackouts: list[JobAssetBlackoutInput] = Field(default_factory=list)
    rules: JobPlanningRulesInput | None = None
    constraints: SchedulingConstraintsInput | None = None
    solver_options: SolverOptionsInput | None = None


class JobAssignment(TraceSourceModel):
    work_order_id: str
    reference: str = ""
    technician_id: str
    scheduled_date: str
    asset_id: str | None = None
    priority: str | None = None
    due_date: str | None = None
    on_time: bool = True
    duration_assumed: bool = False
    pinned: bool = False
    kept_technician: bool = False
    kept_date: bool = False


class UnscheduledWorkOrder(TraceSourceModel):
    work_order_id: str
    reference: str = ""
    asset_id: str | None = None
    priority: str | None = None
    due_date: str | None = None
    duration_hours: float = 0.0
    required_skill_ids: list[str] = Field(default_factory=list)
    eligible_technician_count: int = 0
    partial_technician_id: str | None = None
    partial_date: str | None = None
    deferral: JustifiedDeferral | None = None


class DroppedWorkOrderAssignment(TraceSourceModel):
    work_order_id: str
    technician_id: str | None = None
    scheduled_date: str | None = None
    lifecycle: str = ""
    reason: str
    was_pinned: bool = False


class JobSolveMetrics(TraceSourceModel):
    solve_millis: int = 0
    terminated_by: str = ""
    deterministic: bool = True
    random_seed: int = 0
    technician_count: int = 0
    work_order_count: int = 0
    planning_day_count: int = 0
    scheduled_count: int = 0


class JobPlanResult(TraceSourceModel):
    run_id: str = ""
    snapshot_version: int | None = None
    status: str = "completed"
    snapshot_hash: str | None = None
    score: Score | None = None
    assignments: list[JobAssignment] = Field(default_factory=list)
    unscheduled_work_orders: list[UnscheduledWorkOrder] = Field(default_factory=list)
    dropped_assignments: list[DroppedWorkOrderAssignment] = Field(default_factory=list)
    explanations: list[ConstraintExplanation] = Field(default_factory=list)
    metrics: JobSolveMetrics | None = None
    failure_reason: str | None = None


class JobExperimentScenarioInput(TraceSourceModel):
    id: str
    label: str
    extra_asset_blackouts: list[JobAssetBlackoutInput] | None = None
    exclude_technician_ids: list[str] | None = None
    extra_work_orders: list[JobWorkOrderInput] | None = None
    capacity_multiplier: float | None = None


class JobExperimentInput(TraceSourceModel):
    run_id: str | None = None
    base_request: JobPlanInput
    scenarios: list[JobExperimentScenarioInput]


class JobExperimentScenarioMetrics(TraceSourceModel):
    total_work_orders: int = 0
    scheduled_work_orders: int = 0
    unscheduled_work_orders: int = 0
    coverage_percent: float = 0.0
    on_time_work_orders: int = 0
    late_work_orders: int = 0
    p1_scheduled: int = 0
    p1_total: int = 0
    churn_count: int = 0
    solve_millis: int = 0


class JobExperimentScenarioResult(TraceSourceModel):
    id: str | None = None
    label: str | None = None
    feasible: bool = True
    score: Score | None = None
    metrics: JobExperimentScenarioMetrics | None = None
    scheduled_count: int | None = None
    deferred_count: int | None = None
    p1_on_time_count: int | None = None
    total_work_orders: int | None = None
    late_days_total: int | None = None
    pareto_optimal: bool = False
    recommended: bool = False
    headline_delta: str | None = None
    result: JobPlanResult | None = None


class JobExperimentResult(TraceSourceModel):
    run_id: str | None = None
    scenarios: list[JobExperimentScenarioResult] = Field(default_factory=list)
    recommended_scenario_id: str | None = None
    pareto_frontier_ids: list[str] = Field(default_factory=list)


# ── Mode 3: Machines / Production Lines / Job-Shop ───────────────────────────────────────────


class MachinePlanningWindow(TraceSourceModel):
    starts_at: str
    ends_at: str
    time_zone: str = "UTC"


class MachineTimeWindow(TraceSourceModel):
    starts_at: str
    ends_at: str


class MachineBlackout(TraceSourceModel):
    machine_id: str | None = None
    starts_at: str
    ends_at: str
    reason: str | None = None


class MachineResourceInput(TraceSourceModel):
    id: str
    name: str = ""
    capabilities: list[str] = Field(default_factory=list)
    site_id: str | None = None
    hourly_cost: float | None = None
    required_operator_skills: list[str] = Field(default_factory=list)
    operating_windows: list[MachineTimeWindow] = Field(default_factory=list)
    blackouts: list[MachineBlackout] = Field(default_factory=list)


class MachineOperatorInput(TraceSourceModel):
    id: str
    name: str = ""
    skill_ids: list[str] = Field(default_factory=list)
    site_id: str | None = None
    available_windows: list[MachineTimeWindow] = Field(default_factory=list)


class MachineOperationInput(TraceSourceModel):
    id: str
    name: str = ""
    required_capability: str | None = None
    duration_minutes: int
    setup_group: str | None = None
    predecessor_operation_ids: list[str] = Field(default_factory=list)
    allowed_machine_ids: list[str] = Field(default_factory=list)
    required_operator_skill_ids: list[str] = Field(default_factory=list)
    pinned_machine_id: str | None = None
    pinned_starts_at: str | None = None


class MachineJobInput(TraceSourceModel):
    id: str
    reference: str = ""
    operations: list[MachineOperationInput] = Field(default_factory=list)
    priority: str | None = "normal"
    release_at: str | None = None
    due_at: str | None = None


class MachineChangeoverRuleInput(TraceSourceModel):
    machine_id: str | None = None
    from_setup_group: str
    to_setup_group: str
    minutes: int


class MachineSchedulingRulesInput(TraceSourceModel):
    respect_operating_windows: bool = True
    respect_blackouts: bool = True
    respect_operator_availability: bool = True
    enforce_precedence: bool = True
    allow_unassigned: bool = True


class MachineSolverOptionsInput(TraceSourceModel):
    random_seed: int | None = None
    max_unimproved_step_count: int | None = None
    unimproved_step_count_limit: int | None = None
    step_count_limit: int | None = None
    max_seconds_spent: int | None = None


class MachineExistingAssignmentInput(TraceSourceModel):
    operation_id: str
    machine_id: str
    starts_at: str
    operator_id: str | None = None


class MachinePlanInput(TraceSourceModel):
    run_id: str | None = None
    workspace_id: str | None = None
    window: MachinePlanningWindow
    machines: list[MachineResourceInput] = Field(default_factory=list)
    jobs: list[MachineJobInput] = Field(default_factory=list)
    operators: list[MachineOperatorInput] = Field(default_factory=list)
    changeover_rules: list[MachineChangeoverRuleInput] = Field(default_factory=list)
    default_changeover_minutes: int = 0
    rules: MachineSchedulingRulesInput = Field(default_factory=MachineSchedulingRulesInput)
    trade_off_profile: str = "balanced"
    solver_options: MachineSolverOptionsInput | None = None
    existing_assignments: list[MachineExistingAssignmentInput] = Field(default_factory=list)


class MachineOperationAssignment(TraceSourceModel):
    operation_id: str | None = None
    job_id: str | None = None
    job_reference: str | None = None
    operation_name: str | None = None
    machine_id: str | None = None
    machine_name: str | None = None
    operator_id: str | None = None
    starts_at: str | None = None
    ends_at: str | None = None
    setup_starts_at: str | None = None
    setup_group: str | None = None
    changeover_minutes: int = 0
    duration_minutes: int = 0
    sequence_index: int = 0
    on_time: bool = True
    late_minutes: int = 0
    pinned: bool = False


class MachineReason(TraceSourceModel):
    code: str
    message: str


class MachineUnassignedOperation(TraceSourceModel):
    operation_id: str | None = None
    job_id: str | None = None
    job_reference: str | None = None
    operation_name: str | None = None
    required_capability: str | None = None
    duration_minutes: int = 0
    reason: str | None = None
    actionable_hint: str | None = None
    eligible_machine_count: int = 0
    reasons: list[MachineReason] = Field(default_factory=list)


class MachineConstraintViolation(TraceSourceModel):
    code: str | None = None
    rule_id: str | None = None
    severity: str | None = None
    level: str | None = None
    message: str | None = None
    operation_id: str | None = None
    operation_ids: list[str] = Field(default_factory=list)
    machine_id: str | None = None
    machine_ids: list[str] = Field(default_factory=list)
    operator_id: str | None = None
    impact: int | None = None


class MachineResourceSummary(TraceSourceModel):
    machine_id: str | None = None
    machine_name: str | None = None
    assigned_operation_count: int | None = None
    operation_count: int | None = None
    total_run_minutes: int | None = None
    run_minutes: int | None = None
    total_changeover_minutes: int | None = None
    changeover_minutes: int | None = None
    available_minutes: int | None = None
    utilization_percent: float = 0.0
    estimated_cost: float | None = None


class MachineSolveMetrics(TraceSourceModel):
    total_operations: int = 0
    assigned_operations: int | None = None
    scheduled_operations: int | None = None
    unassigned_operations: int = 0
    coverage_percent: float | None = None
    makespan_minutes: int = 0
    total_changeover_minutes: int = 0
    total_late_minutes: int = 0
    on_time_jobs: int | None = None
    on_time_job_count: int | None = None
    total_jobs: int | None = None
    total_job_count: int | None = None
    average_utilization_percent: float = 0.0
    estimated_total_cost: float | None = None
    estimated_cost: float | None = None


class MachinePlanResult(TraceSourceModel):
    run_id: str | None = None
    status: str | None = None
    feasible: bool = True
    hard_score: int = 0
    medium_score: int = 0
    soft_score: int = 0
    trade_off_profile: str | None = None
    deterministic: bool = True
    solve_millis: int = 0
    assignments: list[MachineOperationAssignment] = Field(default_factory=list)
    unassigned: list[MachineUnassignedOperation] = Field(default_factory=list)
    violations: list[MachineConstraintViolation] = Field(default_factory=list)
    machine_summaries: list[MachineResourceSummary] = Field(default_factory=list)
    metrics: MachineSolveMetrics | None = None
    failure_reason: str | None = None


class MachineCheckResult(TraceSourceModel):
    run_id: str | None = None
    feasible: bool = True
    hard_score: int = 0
    medium_score: int = 0
    soft_score: int = 0
    assignments: list[MachineOperationAssignment] = Field(default_factory=list)
    unassigned: list[MachineUnassignedOperation] = Field(default_factory=list)
    violations: list[MachineConstraintViolation] = Field(default_factory=list)
    machine_summaries: list[MachineResourceSummary] = Field(default_factory=list)
    metrics: MachineSolveMetrics | None = None


class MachineScenarioBlackout(TraceSourceModel):
    machine_id: str
    starts_at: str
    ends_at: str
    reason: str | None = None


class MachineExperimentScenarioInput(TraceSourceModel):
    id: str
    label: str
    trade_off_profile: str | None = None
    extra_blackouts: list[MachineScenarioBlackout] | None = None
    disable_machine_ids: list[str] | None = None
    rush_jobs: list[MachineJobInput] | None = None
    changeover_multiplier: float | None = None
    duration_multiplier: float | None = None


class MachineExperimentInput(TraceSourceModel):
    run_id: str | None = None
    base_request: MachinePlanInput
    scenarios: list[MachineExperimentScenarioInput]


class MachineExperimentScenarioResult(TraceSourceModel):
    id: str | None = None
    label: str | None = None
    trade_off_profile: str | None = None
    feasible: bool = True
    metrics: MachineSolveMetrics | None = None
    pareto_optimal: bool = False
    recommended: bool = False
    headline_delta: str | None = None
    result: MachinePlanResult | None = None


class MachineExperimentResult(TraceSourceModel):
    run_id: str | None = None
    scenarios: list[MachineExperimentScenarioResult] = Field(default_factory=list)
    recommended_scenario_id: str | None = None
    pareto_frontier_ids: list[str] = Field(default_factory=list)


# ── Jev-First 0-Credit Setup Suggester & Integration Kit ─────────────────────────────────────


class SuggestSetupInput(TraceSourceModel):
    description: str | None = None
    sample_headers: list[str] | None = None
    app_module_names: list[str] | None = None
    target_language: SetupTargetLanguage | None = None
    time_zone: str | None = None


class DetectedSignal(TraceSourceModel):
    category: str
    source: str
    token: str
    weight: float


class FieldMappingHint(TraceSourceModel):
    source_header: str
    target_field: str
    confidence: float
    mode: str | None = None
    transform_hint: str | None = None
    excluded_for_eu_ai_act: bool = False


class TrainableModelOpportunity(TraceSourceModel):
    id: str
    name: str
    description: str
    operational_features: list[str] = Field(default_factory=list)
    telemetry_endpoint: str = ""
    personal_behavioral_data_used: bool = False


class IntegrationKit(TraceSourceModel):
    mode: str = ""
    language: str = ""
    primary_language: str | None = None
    endpoint_path: str | None = None
    install_command: str = ""
    install_commands: dict[str, str] = Field(default_factory=dict)
    code_snippet: str = ""
    typescript: str | None = None
    python: str | None = None
    curl: str | None = None
    csharp: str | None = None
    webhook_snippet: str = ""
    webhook_verifier: str | None = None
    mcp_config_snippet: str = ""
    mcp_config: str | None = None
    recommended_mcp_tools: list[str] = Field(default_factory=list)
    field_mappings: list[FieldMappingHint] = Field(default_factory=list)

    @model_validator(mode="after")
    def _normalize_kit_aliases(self) -> IntegrationKit:
        lang = (self.language or self.primary_language or "typescript").lower()
        if not self.language and self.primary_language:
            self.language = self.primary_language
        if not self.primary_language and self.language:
            self.primary_language = self.language
        if not self.install_command and self.install_commands:
            self.install_command = self.install_commands.get(lang) or next(iter(self.install_commands.values()), "")
        if not self.code_snippet:
            by_lang = {
                "typescript": self.typescript,
                "python": self.python,
                "curl": self.curl,
                "csharp": self.csharp,
            }
            self.code_snippet = by_lang.get(lang) or self.typescript or self.python or self.curl or self.csharp or ""
        if not self.webhook_snippet and self.webhook_verifier:
            self.webhook_snippet = self.webhook_verifier
        if not self.mcp_config_snippet and self.mcp_config:
            self.mcp_config_snippet = self.mcp_config
        return self


class SuggestSetupResult(TraceSourceModel):
    recommended_mode: SchedulingMode | str
    confidence: float
    needs_ai_refinement: bool
    reasoning: str
    detected_signals: list[str | DetectedSignal] = Field(default_factory=list)
    starter_rules: dict[str, Any] = Field(default_factory=dict)
    starter_payload: dict[str, Any] = Field(default_factory=dict)
    field_mapping_hints: list[FieldMappingHint] = Field(default_factory=list)
    trainable_model_opportunities: list[TrainableModelOpportunity] = Field(default_factory=list)
    integration_kit: IntegrationKit
    next_steps: list[str] = Field(default_factory=list)
