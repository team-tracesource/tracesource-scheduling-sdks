export type TradeOffProfile = "balanced" | "fairer" | "cheaper";

export type EndUserScope =
  | "scheduling:self"
  | "tracesight:capture"
  | "tracesight:review";

export interface ClientOptions {
  /** Server API key (`ts_live_...` / `ts_test_...`) or Workspace Bearer token for Lab endpoints. */
  apiKey: string;
  /** Base API URL, e.g. `https://api.tracesource.co`. Defaults to `https://api.tracesource.co`. */
  baseUrl?: string;
  /** Request timeout in milliseconds. Defaults to 30000. */
  timeoutMs?: number;
  /** Max retries on 429 / 502 / 503 / 504. Defaults to 2. */
  maxRetries?: number;
  /** Optional custom fetch implementation (defaults to global fetch). */
  fetch?: typeof globalThis.fetch;
}

export interface RequestOptions {
  /** Optional explicit Idempotency-Key (auto-generated UUID on mutating calls if omitted). */
  idempotencyKey?: string;
  /** Optional customerId query parameter when operating on behalf of a specific developer customer. */
  customerId?: string;
  /** Optional AbortSignal for request cancellation. */
  signal?: AbortSignal;
}

// ── Access & Webhooks (Partner Developer Platform) ───────────────────────────────────────────

export interface CreateEndUserTokenInput {
  customerId: string;
  userId: string;
  scopes: EndUserScope[];
}

export interface EndUserToken {
  token: string;
  expiresAt: string;
  mode: "test" | "live";
  customerId: string;
  userId: string;
  scopes: string[];
}

export interface CustomerInput {
  name: string;
  timeZone: string;
  swapsNeedApproval?: boolean;
}

export interface Customer {
  customerId: string;
  name: string;
  timeZone: string;
  swapsNeedApproval: boolean;
  createdAt: string;
}

export interface CursorPage<T> {
  items: T[];
  nextCursor: string | null;
}

export interface OffsetPage<T> {
  items: T[];
  page: number;
  pageSize: number;
  total: number;
}

export interface CreateWebhookInput {
  url: string;
  events: string[];
}

export interface Webhook {
  webhookId: string;
  url: string;
  events: string[];
  enabled: boolean;
  secretLastFour: string;
  createdAt: string;
}

export interface CreatedWebhook {
  webhook: Webhook;
  signingSecret: string | null;
}

// ── Partner Scheduling API (/api/v1/scheduling/*) ────────────────────────────────────────────

export interface TimeSpan {
  startsAt: string;
  endsAt: string;
}

export interface StaffSkillInput {
  skillId: string;
  validUntil?: string;
}

export interface StaffInput {
  staffId: string;
  name: string;
  roleIds: string[];
  skills?: StaffSkillInput[];
  contractHoursPerWeek?: number;
  onCall?: boolean;
  hourlyCost?: number;
  unavailable?: TimeSpan[];
  leave?: TimeSpan[];
  otherShifts?: TimeSpan[];
}

export interface LockedAssignmentInput {
  staffId: string;
  locked: boolean;
}

export interface ShiftInput {
  shiftId: string;
  roleId: string;
  startsAt: string;
  endsAt: string;
  staffNeeded?: number;
  breakMinutes?: number;
  skillIds?: string[];
  assigned?: LockedAssignmentInput[];
}

export interface RosterRulesInput {
  minRestHours?: number;
  maxDaysInARow?: number;
  maxNightsInARow?: number;
  weeklyRestHours?: number;
  fullTimeHoursPerWeek?: number;
  maxDailyHours?: number;
  maxWeeklyHours?: number;
  maxAverageWeeklyHours?: number;
  averageFollowsContract?: boolean;
  nightStartsAt?: string;
  nightEndsAt?: string;
}

export interface RosterInput {
  siteId: string;
  timeZone: string;
  startsAt: string;
  endsAt: string;
  staff: StaffInput[];
  shifts: ShiftInput[];
  rules?: RosterRulesInput;
}

export interface RosterScore {
  hard: number;
  soft: number;
  feasible: boolean;
}

export interface RosterAssignment {
  shiftId: string;
  staffId?: string;
  employeeId?: string;
  startsAt: string;
  endsAt: string;
  roleId?: string;
  locked?: boolean;
}

export interface Roster {
  rosterId: string;
  customerId: string;
  siteId: string;
  timeZone: string;
  startsAt: string;
  endsAt: string;
  status: string;
  basedOnRosterId?: string | null;
  score?: RosterScore | null;
  assignments?: RosterAssignment[];
  openShifts?: Record<string, unknown>[];
  brokenRules?: Record<string, unknown>[];
  createdAt?: string;
  finishedAt?: string | null;
  publishedAt?: string | null;
  [key: string]: unknown;
}

export interface CoverQuery {
  shiftId: string;
}

export interface ReplanInput {
  absentStaffIds?: string[];
  leave?: Array<{ staffId: string; startsAt: string; endsAt: string }>;
  [key: string]: unknown;
}

export interface RequestDecisionInput {
  decision: "approve" | "decline";
  note?: string;
}

// ── Workspace Scheduling Lab: Generic Constraints, Dataset Import & What-If Experiments ──────

export interface SiteTravelRule {
  fromSiteId: string;
  toSiteId: string;
  minutes: number;
}

export interface TagPairRule {
  anchorTag: string;
  partnerTag: string;
}

export interface EmployeeSeparationRule {
  firstEmployeeId: string;
  secondEmployeeId: string;
}

export interface WorkingTimeRules {
  minRestHours: number;
  maxConsecutiveDays: number;
  maxConsecutiveNights: number;
  maxConsecutiveWeekends?: number;
  fullTimeHoursPerWeek: number;
  nightWindowStart: string;
  nightWindowEnd: string;
  minWeeklyRestHours?: number;
  maxDailyHours?: number;
  maxWeeklyHours?: number;
  maxAverageWeeklyHours?: number;
  averagePeriodWeeks?: number;
  averageFollowsContract?: boolean;
  maxShiftsPerWeek?: number;
  minDaysOffPerWeek?: number;
  maxAverageNightWorkerHours?: number;
  leaveCountsAsWorkedTime?: boolean;
  pairWeekends?: boolean;
  maxDistinctSitesPerWeek?: number;
  siteTravelMinutes?: SiteTravelRule[];
  mustPairTags?: TagPairRule[];
  mustSeparateEmployees?: EmployeeSeparationRule[];
  noticeWindowDays?: number;
  noticeWindowReferenceAt?: string;
}

export interface ImportDatasetInput {
  name: string;
  description?: string;
  siteId: string;
  timeZone: string;
  windowStartsAt: string;
  windowEndsAt: string;
  employeesCsv?: string;
  shiftsCsv?: string;
  absencesCsv?: string;
  snapshot?: Record<string, unknown>;
  rules?: WorkingTimeRules;
  dryRun?: boolean;
}

export interface DatasetImportIssue {
  table: string;
  row: number;
  field: string;
  message: string;
}

export interface DatasetSummary {
  id: string;
  name: string;
  description?: string | null;
  source: "csv" | "json" | string;
  siteId: string;
  timeZone: string;
  windowStartsAt: string;
  windowEndsAt: string;
  employeeCount: number;
  shiftCount: number;
  totalHeadCount: number;
  absenceCount: number;
  roles: string[];
  tags: string[];
  createdAt: string;
  updatedAt: string;
}

export interface DatasetImportResult {
  valid: boolean;
  employeeCount: number;
  shiftCount: number;
  totalHeadCount: number;
  absenceCount: number;
  roles: string[];
  tags: string[];
  contractBands: Record<string, number>;
  issues: DatasetImportIssue[];
  dataset?: DatasetSummary | null;
}

export interface AbsenceOverlay {
  employeeId: string;
  startsAt: string;
  endsAt: string;
}

export interface ContractBandAverage {
  band: string;
  headcount: number;
  targetWeeklyHours: number;
  avgScheduledWeeklyHours: number;
}

export interface DailyCoverageSummary {
  date: string;
  dayOfWeek: string;
  filledHeads: number;
  openHeads: number;
}

export interface TranslateWhatIfInput {
  prompt: string;
  windowStartsAt?: string;
  sampleEmployeeIds?: string[];
  defaultRoleId?: string;
  defaultSiteId?: string;
  baseRules?: Partial<WorkingTimeRules>;
}

export interface TranslateWhatIfResult {
  supported: boolean;
  plainEnglishSummary?: string | null;
  scenario?: ExperimentScenarioInput | null;
  unsupportedReason?: string | null;
}

export interface PromoteScenarioInput {
  appId?: string;
  startsAt?: string;
  endsAt?: string;
  siteId?: string;
}

export interface PromoteScenarioResult {
  runId: string;
  status: string;
  appId: string;
  scenarioId: string;
  scenarioLabel: string;
  stressTestNote?: string | null;
}

export interface ExperimentScenarioInput {
  id: string;
  label: string;
  tradeOffProfile?: TradeOffProfile;
  portfolioSeeds?: number;
  excludeEmployeeIds?: string[];
  extraAbsences?: AbsenceOverlay[];
  demandMultiplier?: number;
  workingTimeRulesOverride?: Partial<WorkingTimeRules>;
  resilienceShockCount?: number;
}

export interface StartExperimentInput {
  name: string;
  datasetId?: string;
  appId?: string;
  startsAt?: string;
  endsAt?: string;
  siteId?: string;
  scenarios: ExperimentScenarioInput[];
  idempotencyKey?: string;
}

export interface ResilienceSummary {
  shocksSimulated: number;
  affectedEmployeeIds: string[];
  freedHeads: number;
  refilledHeads: number;
  otherShiftsMoved: number;
  resiliencePercent: number;
}

export interface ExperimentScenarioResult {
  id: string;
  label: string;
  tradeOffProfile: string;
  score: RosterScore;
  feasible: boolean;
  filledHeads: number;
  totalHeads: number;
  unfilledHeads: number;
  coveragePercent: number;
  brokenRuleCount: number;
  weekendUnfairnessPenalty: number;
  nightUnfairnessPenalty: number;
  contractDeviationPenalty: number;
  hoursOffContractAvg?: number;
  contractBandAverages?: ContractBandAverage[];
  dailyCoverage?: DailyCoverageSummary[];
  labourCostPenalty: number;
  churnCount: number;
  paretoOptimal: boolean;
  solveMillis: number;
  resilience?: ResilienceSummary | null;
}

export interface ExperimentView {
  id: string;
  name: string;
  status: "queued" | "running" | "completed" | "failed" | "cancelled" | string;
  datasetId?: string | null;
  appId?: string | null;
  siteId?: string | null;
  scenarioCount: number;
  paretoFrontierIds: string[];
  recommendedScenarioId?: string | null;
  totalSolveMillis: number;
  failureReason?: string | null;
  result?: { scenarios: ExperimentScenarioResult[] } | null;
  createdAt: string;
  updatedAt: string;
  completedAt?: string | null;
}

export interface PollOptions {
  /** Milliseconds between polls. Defaults to 1500. */
  intervalMs?: number;
  /** Maximum total wait milliseconds. Defaults to 120000. */
  timeoutMs?: number;
  signal?: AbortSignal;
}

// ── Shared Universal Scheduling Contracts ────────────────────────────────────────────────────

export type SchedulingMode = "rosters" | "jobs" | "machines" | "hybrid";

export type SetupTargetLanguage = "typescript" | "python" | "curl" | "csharp";

export interface SchedulingSkillInput {
  id: string;
  validFrom?: string | null;
  validUntil?: string | null;
}

export interface ConstraintSettingInput {
  id: string;
  enabled?: boolean;
  weight?: number | null;
}

export interface SchedulingConstraintsInput {
  hard?: ConstraintSettingInput[];
  soft?: ConstraintSettingInput[];
}

export interface SolverOptionsInput {
  randomSeed?: number;
  unimprovedStepCountLimit?: number | null;
  stepCountLimit?: number | null;
  maxSecondsSpent?: number | null;
  portfolioSeeds?: number;
  tradeOffProfile?: TradeOffProfile | string | null;
}

export interface ConstraintExplanation {
  constraintId: string;
  constraintName: string;
  level: string;
  weight: number;
  matchCount: number;
  score: RosterScore;
  sampleMatches?: string[];
}

export interface JustifiedDeferral {
  code: string;
  summary: string;
  blockingFactors: string[];
  actionableHint: string;
}

// ── Mode 2: Jobs / Work Orders / Field Maintenance (/api/v1/scheduling/jobs/*) ───────────────

export interface JobPlanningWindow {
  startsAt?: string;
  endsAt?: string;
  /** Explicit local calendar dates (`yyyy-MM-dd`) in `site.timeZone`. */
  dates: string[];
}

export interface JobSite {
  id: string;
  timeZone: string;
}

export interface JobTechnicianInput {
  id: string;
  displayName?: string;
  siteId?: string | null;
  skills?: SchedulingSkillInput[];
  dailyCapacityHours?: number;
  /** Local calendar dates (`yyyy-MM-dd`) this technician may be assigned work on. */
  workingDates?: string[];
  hourlyCost?: number | null;
  tags?: string[];
  [key: string]: unknown;
}

export interface JobWorkOrderInput {
  id: string;
  reference?: string;
  assetId?: string | null;
  siteId?: string | null;
  workType?: string | null;
  priority?: "p1" | "p2" | "p3" | "p4" | string | null;
  durationHours: number;
  durationAssumed?: boolean;
  /** Local due date (`yyyy-MM-dd`, inclusive). Null/omitted means no deadline. */
  dueDate?: string | null;
  requiredSkillIds?: string[];
  lifecycle?: string;
  [key: string]: unknown;
}

export interface JobExistingAssignmentInput {
  workOrderId: string;
  technicianId?: string | null;
  scheduledDate?: string | null;
  lifecycle?: string;
  pinned?: boolean;
  durationHours?: number | null;
}

export interface JobAssetBlackoutInput {
  assetId: string;
  dates: string[];
  reason?: string | null;
}

export interface JobPlanningRulesInput {
  defaultDailyCapacityHours?: number;
  workingWeekdays?: string[];
  respectAssetAvailability?: boolean;
  [key: string]: unknown;
}

export interface JobPlanInput {
  runId?: string;
  workspaceId?: string;
  appId?: string;
  snapshotVersion?: number;
  window: JobPlanningWindow;
  site: JobSite;
  technicians: JobTechnicianInput[];
  workOrders: JobWorkOrderInput[];
  existingAssignments?: JobExistingAssignmentInput[];
  assetBlackouts?: JobAssetBlackoutInput[];
  rules?: JobPlanningRulesInput;
  constraints?: SchedulingConstraintsInput;
  solverOptions?: SolverOptionsInput;
  [key: string]: unknown;
}

export interface JobAssignment {
  workOrderId: string;
  reference?: string;
  technicianId: string;
  scheduledDate: string;
  assetId?: string | null;
  priority?: string | null;
  dueDate?: string | null;
  onTime?: boolean;
  durationAssumed?: boolean;
  pinned?: boolean;
  keptTechnician?: boolean;
  keptDate?: boolean;
  [key: string]: unknown;
}

export interface UnscheduledWorkOrder {
  workOrderId: string;
  reference?: string;
  assetId?: string | null;
  priority?: string | null;
  dueDate?: string | null;
  durationHours?: number;
  requiredSkillIds?: string[];
  eligibleTechnicianCount?: number;
  partialTechnicianId?: string | null;
  partialDate?: string | null;
  deferral?: JustifiedDeferral | null;
  [key: string]: unknown;
}

export interface DroppedWorkOrderAssignment {
  workOrderId: string;
  technicianId?: string | null;
  scheduledDate?: string | null;
  lifecycle?: string;
  reason: string;
  wasPinned?: boolean;
}

export interface JobSolveMetrics {
  solveMillis: number;
  terminatedBy: string;
  deterministic: boolean;
  randomSeed: number;
  technicianCount: number;
  workOrderCount: number;
  planningDayCount: number;
  scheduledCount: number;
  [key: string]: unknown;
}

export interface JobPlanResult {
  runId: string;
  snapshotVersion?: number;
  status: string;
  snapshotHash?: string;
  score?: RosterScore | null;
  assignments: JobAssignment[];
  unscheduledWorkOrders: UnscheduledWorkOrder[];
  droppedAssignments?: DroppedWorkOrderAssignment[];
  explanations?: ConstraintExplanation[];
  metrics?: JobSolveMetrics | null;
  failureReason?: string | null;
  [key: string]: unknown;
}

export interface JobExperimentScenarioInput {
  id: string;
  label: string;
  extraAssetBlackouts?: JobAssetBlackoutInput[];
  excludeTechnicianIds?: string[];
  extraWorkOrders?: JobWorkOrderInput[];
  /** Multiplies each technician's `dailyCapacityHours` (e.g. `1.2` for +20% capacity). */
  capacityMultiplier?: number | null;
  [key: string]: unknown;
}

export interface JobExperimentInput {
  runId?: string;
  baseRequest: JobPlanInput;
  scenarios: JobExperimentScenarioInput[];
  [key: string]: unknown;
}

export interface JobExperimentScenarioMetrics {
  totalWorkOrders: number;
  scheduledWorkOrders: number;
  unscheduledWorkOrders: number;
  coveragePercent: number;
  onTimeWorkOrders: number;
  lateWorkOrders: number;
  p1Scheduled: number;
  p1Total: number;
  churnCount: number;
  solveMillis: number;
  [key: string]: unknown;
}

export interface JobExperimentScenarioResult {
  id?: string | null;
  label?: string | null;
  feasible: boolean;
  score?: RosterScore | null;
  metrics?: JobExperimentScenarioMetrics | null;
  scheduledCount?: number;
  deferredCount?: number;
  p1OnTimeCount?: number;
  totalWorkOrders?: number;
  lateDaysTotal?: number;
  paretoOptimal: boolean;
  recommended?: boolean;
  headlineDelta?: string | null;
  result?: JobPlanResult | null;
  [key: string]: unknown;
}

export interface JobExperimentResult {
  runId?: string | null;
  scenarios: JobExperimentScenarioResult[];
  recommendedScenarioId?: string | null;
  paretoFrontierIds: string[];
  [key: string]: unknown;
}

// ── Mode 3: Machines / Production Lines / Job-Shop (/api/v1/scheduling/machines/*) ───────────

export type MachineTradeOffProfile =
  | "balanced"
  | "fastest"
  | "min_changeover"
  | "on_time"
  | "cheapest";

export interface MachinePlanningWindow {
  startsAt: string;
  endsAt: string;
  timeZone?: string;
}

export interface MachineTimeWindow {
  startsAt: string;
  endsAt: string;
}

export interface MachineBlackout {
  /** Optional when nested inside `MachineResource.blackouts`; targets a machine in scenario overlays. */
  machineId?: string | null;
  startsAt: string;
  endsAt: string;
  reason?: string | null;
}

export interface MachineResourceInput {
  id: string;
  name: string;
  capabilities: string[];
  siteId?: string | null;
  hourlyCost?: number | null;
  requiredOperatorSkills?: string[];
  /** Empty means continuously operating across `window`. */
  operatingWindows?: MachineTimeWindow[];
  blackouts?: MachineBlackout[];
  [key: string]: unknown;
}

export interface MachineOperatorInput {
  id: string;
  name: string;
  skillIds: string[];
  siteId?: string | null;
  /** Empty means continuously available across `window`. */
  availableWindows?: MachineTimeWindow[];
  [key: string]: unknown;
}

export interface MachineOperationInput {
  id: string;
  name: string;
  requiredCapability?: string | null;
  durationMinutes: number;
  setupGroup?: string | null;
  predecessorOperationIds?: string[];
  allowedMachineIds?: string[];
  requiredOperatorSkillIds?: string[];
  pinnedMachineId?: string | null;
  pinnedStartsAt?: string | null;
  [key: string]: unknown;
}

export interface MachineJobInput {
  id: string;
  reference: string;
  operations: MachineOperationInput[];
  /** `p1`..`p4` or `"normal"`. */
  priority?: "p1" | "p2" | "p3" | "p4" | "normal" | string | null;
  releaseAt?: string | null;
  dueAt?: string | null;
  [key: string]: unknown;
}

export interface MachineChangeoverRuleInput {
  /** Null/omitted applies globally across all machines; a specific `machineId` overrides global rules. */
  machineId?: string | null;
  fromSetupGroup: string;
  toSetupGroup: string;
  minutes: number;
}

export interface MachineSchedulingRulesInput {
  respectOperatingWindows?: boolean;
  respectBlackouts?: boolean;
  respectOperatorAvailability?: boolean;
  enforcePrecedence?: boolean;
  allowUnassigned?: boolean;
  [key: string]: unknown;
}

export interface MachineSolverOptionsInput {
  randomSeed?: number | null;
  maxUnimprovedStepCount?: number | null;
  unimprovedStepCountLimit?: number | null;
  stepCountLimit?: number | null;
  maxSecondsSpent?: number | null;
}

export interface MachineExistingAssignmentInput {
  operationId: string;
  machineId: string;
  startsAt: string;
  operatorId?: string | null;
}

export interface MachinePlanInput {
  runId?: string;
  workspaceId?: string;
  window: MachinePlanningWindow;
  machines: MachineResourceInput[];
  jobs: MachineJobInput[];
  operators?: MachineOperatorInput[];
  changeoverRules?: MachineChangeoverRuleInput[];
  defaultChangeoverMinutes?: number;
  rules?: MachineSchedulingRulesInput;
  tradeOffProfile?: MachineTradeOffProfile | string;
  solverOptions?: MachineSolverOptionsInput;
  existingAssignments?: MachineExistingAssignmentInput[];
  [key: string]: unknown;
}

export interface MachineOperationAssignment {
  operationId?: string | null;
  jobId?: string | null;
  jobReference?: string | null;
  operationName?: string | null;
  machineId?: string | null;
  machineName?: string | null;
  operatorId?: string | null;
  startsAt?: string | null;
  endsAt?: string | null;
  setupStartsAt?: string | null;
  setupGroup?: string | null;
  changeoverMinutes: number;
  durationMinutes: number;
  sequenceIndex: number;
  onTime?: boolean;
  lateMinutes: number;
  pinned: boolean;
  [key: string]: unknown;
}

export interface MachineReason {
  code: string;
  message: string;
}

export interface MachineUnassignedOperation {
  operationId?: string | null;
  jobId?: string | null;
  jobReference?: string | null;
  operationName?: string | null;
  requiredCapability?: string | null;
  durationMinutes?: number;
  reason?: string | null;
  actionableHint?: string | null;
  eligibleMachineCount?: number;
  reasons?: MachineReason[];
  [key: string]: unknown;
}

export interface MachineConstraintViolation {
  code?: string | null;
  ruleId?: string | null;
  severity?: string | null;
  level?: string | null;
  message?: string | null;
  operationId?: string | null;
  operationIds?: string[];
  machineId?: string | null;
  machineIds?: string[];
  operatorId?: string | null;
  impact?: number | null;
  [key: string]: unknown;
}

export interface MachineResourceSummary {
  machineId?: string | null;
  machineName?: string | null;
  assignedOperationCount?: number;
  operationCount?: number;
  totalRunMinutes?: number;
  runMinutes?: number;
  totalChangeoverMinutes?: number;
  changeoverMinutes?: number;
  availableMinutes?: number;
  utilizationPercent: number;
  estimatedCost?: number | null;
  [key: string]: unknown;
}

export interface MachineSolveMetrics {
  totalOperations: number;
  assignedOperations?: number;
  scheduledOperations?: number;
  unassignedOperations: number;
  coveragePercent?: number;
  makespanMinutes: number;
  totalChangeoverMinutes: number;
  totalLateMinutes: number;
  onTimeJobs?: number;
  onTimeJobCount?: number;
  totalJobs?: number;
  totalJobCount?: number;
  averageUtilizationPercent: number;
  estimatedTotalCost?: number | null;
  estimatedCost?: number | null;
  [key: string]: unknown;
}

export interface MachinePlanResult {
  runId?: string | null;
  status?: string | null;
  feasible: boolean;
  hardScore: number;
  mediumScore: number;
  softScore: number;
  tradeOffProfile?: string | null;
  deterministic?: boolean;
  solveMillis?: number;
  assignments: MachineOperationAssignment[];
  unassigned: MachineUnassignedOperation[];
  violations: MachineConstraintViolation[];
  machineSummaries?: MachineResourceSummary[];
  metrics?: MachineSolveMetrics | null;
  failureReason?: string | null;
  [key: string]: unknown;
}

export interface MachineCheckResult {
  runId?: string | null;
  feasible: boolean;
  hardScore: number;
  mediumScore: number;
  softScore: number;
  assignments?: MachineOperationAssignment[];
  unassigned: MachineUnassignedOperation[];
  violations: MachineConstraintViolation[];
  machineSummaries?: MachineResourceSummary[];
  metrics?: MachineSolveMetrics | null;
  [key: string]: unknown;
}

export interface MachineScenarioBlackout {
  machineId: string;
  startsAt: string;
  endsAt: string;
  reason?: string | null;
}

export interface MachineExperimentScenarioInput {
  id: string;
  label: string;
  tradeOffProfile?: MachineTradeOffProfile | string | null;
  extraBlackouts?: MachineScenarioBlackout[];
  disableMachineIds?: string[];
  rushJobs?: MachineJobInput[];
  changeoverMultiplier?: number | null;
  durationMultiplier?: number | null;
  [key: string]: unknown;
}

export interface MachineExperimentInput {
  runId?: string;
  baseRequest: MachinePlanInput;
  scenarios: MachineExperimentScenarioInput[];
  [key: string]: unknown;
}

export interface MachineExperimentScenarioResult {
  id?: string | null;
  label?: string | null;
  tradeOffProfile?: string | null;
  feasible: boolean;
  metrics?: MachineSolveMetrics | null;
  paretoOptimal: boolean;
  recommended?: boolean;
  headlineDelta?: string | null;
  result?: MachinePlanResult | null;
  [key: string]: unknown;
}

export interface MachineExperimentResult {
  runId?: string | null;
  scenarios: MachineExperimentScenarioResult[];
  recommendedScenarioId?: string | null;
  paretoFrontierIds: string[];
  [key: string]: unknown;
}

// ── Jev-First 0-Credit Setup Suggester & Integration Kit (/api/v1/scheduling/setup/suggest) ─

export interface SuggestSetupInput {
  description?: string;
  sampleHeaders?: string[];
  appModuleNames?: string[];
  targetLanguage?: SetupTargetLanguage;
  timeZone?: string;
}

export interface DetectedSignal {
  category: string;
  source: string;
  token: string;
  weight: number;
}

export interface FieldMappingHint {
  sourceHeader: string;
  targetField: string;
  confidence: number;
  mode?: string;
  transformHint?: string;
  excludedForEuAiAct?: boolean;
}

export interface TrainableModelOpportunity {
  id: string;
  name: string;
  description: string;
  operationalFeatures: string[];
  telemetryEndpoint: string;
  personalBehavioralDataUsed: boolean;
}

export interface IntegrationKit {
  mode: string;
  language?: string;
  primaryLanguage?: string;
  endpointPath?: string;
  installCommand?: string;
  installCommands?: Record<string, string>;
  codeSnippet?: string;
  typescript?: string;
  python?: string;
  curl?: string;
  csharp?: string;
  webhookSnippet?: string;
  webhookVerifier?: string;
  mcpConfigSnippet?: string;
  mcpConfig?: string;
  recommendedMcpTools?: string[];
  fieldMappings?: FieldMappingHint[];
  [key: string]: unknown;
}

export interface SuggestSetupResult {
  recommendedMode: SchedulingMode;
  confidence: number;
  needsAiRefinement: boolean;
  reasoning: string;
  detectedSignals: Array<string | DetectedSignal>;
  starterRules: Record<string, unknown>;
  starterPayload: Record<string, unknown>;
  fieldMappingHints: FieldMappingHint[];
  trainableModelOpportunities?: TrainableModelOpportunity[];
  integrationKit: IntegrationKit;
  nextSteps?: string[];
  [key: string]: unknown;
}
