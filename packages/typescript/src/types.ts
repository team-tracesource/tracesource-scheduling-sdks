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
