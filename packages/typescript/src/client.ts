import { HttpTransport, sleep } from "./http.js";
import { verifyWebhookSignature, signWebhookPayload } from "./webhooks.js";
import type {
  ClientOptions,
  CoverQuery,
  CreatedWebhook,
  CreateEndUserTokenInput,
  CreateWebhookInput,
  CursorPage,
  Customer,
  CustomerInput,
  DatasetImportResult,
  DatasetSummary,
  EndUserToken,
  ExperimentView,
  ImportDatasetInput,
  OffsetPage,
  PollOptions,
  PromoteScenarioInput,
  PromoteScenarioResult,
  ReplanInput,
  RequestDecisionInput,
  RequestOptions,
  Roster,
  RosterInput,
  StartExperimentInput,
  TranslateWhatIfInput,
  TranslateWhatIfResult,
  Webhook,
} from "./types.js";

const TERMINAL_STATUSES = new Set(["completed", "failed", "cancelled", "published", "stale"]);

export class TraceSourceSchedulingClient {
  private readonly http: HttpTransport;

  public readonly customers: CustomersApi;
  public readonly tokens: TokensApi;
  public readonly webhooks: WebhooksApi;
  public readonly rosters: RostersApi;
  public readonly staff: StaffApi;
  public readonly lab: SchedulingLabApi;

  constructor(options: ClientOptions) {
    this.http = new HttpTransport(options);
    this.customers = new CustomersApi(this.http);
    this.tokens = new TokensApi(this.http);
    this.webhooks = new WebhooksApi(this.http);
    this.rosters = new RostersApi(this.http);
    this.staff = new StaffApi(this.http);
    this.lab = new SchedulingLabApi(this.http);
  }
}

export class CustomersApi {
  constructor(private readonly http: HttpTransport) {}

  list(params?: { cursor?: string; limit?: number }, options?: RequestOptions): Promise<CursorPage<Customer>> {
    return this.http.request({
      method: "GET",
      path: "/api/v1/developer/customers",
      query: { cursor: params?.cursor, limit: params?.limit },
      options,
    });
  }

  upsert(customerId: string, input: CustomerInput, options?: RequestOptions): Promise<Customer> {
    return this.http.request({
      method: "PUT",
      path: `/api/v1/developer/customers/${encodeURIComponent(customerId)}`,
      body: input,
      options,
    });
  }

  delete(customerId: string, options?: RequestOptions): Promise<void> {
    return this.http.request({
      method: "DELETE",
      path: `/api/v1/developer/customers/${encodeURIComponent(customerId)}`,
      options,
    });
  }

  deleteUser(customerId: string, userId: string, options?: RequestOptions): Promise<void> {
    return this.http.request({
      method: "DELETE",
      path: `/api/v1/developer/customers/${encodeURIComponent(customerId)}/users/${encodeURIComponent(userId)}`,
      options,
    });
  }
}

export class TokensApi {
  constructor(private readonly http: HttpTransport) {}

  createEndUserToken(input: CreateEndUserTokenInput, options?: RequestOptions): Promise<EndUserToken> {
    return this.http.request({
      method: "POST",
      path: "/api/v1/developer/end-user-tokens",
      body: input,
      options,
    });
  }
}

export class WebhooksApi {
  public readonly verifySignature = verifyWebhookSignature;
  public readonly signPayload = signWebhookPayload;

  constructor(private readonly http: HttpTransport) {}

  list(params?: { cursor?: string; limit?: number }, options?: RequestOptions): Promise<CursorPage<Webhook>> {
    return this.http.request({
      method: "GET",
      path: "/api/v1/developer/webhooks",
      query: { cursor: params?.cursor, limit: params?.limit },
      options,
    });
  }

  create(input: CreateWebhookInput, options?: RequestOptions): Promise<CreatedWebhook> {
    return this.http.request({
      method: "POST",
      path: "/api/v1/developer/webhooks",
      body: input,
      idempotent: true,
      options,
    });
  }

  test(webhookId: string, options?: RequestOptions): Promise<void> {
    return this.http.request({
      method: "POST",
      path: `/api/v1/developer/webhooks/${encodeURIComponent(webhookId)}/test`,
      idempotent: true,
      options,
    });
  }

  delete(webhookId: string, options?: RequestOptions): Promise<void> {
    return this.http.request({
      method: "DELETE",
      path: `/api/v1/developer/webhooks/${encodeURIComponent(webhookId)}`,
      options,
    });
  }
}

export class RostersApi {
  constructor(private readonly http: HttpTransport) {}

  create(customerId: string, input: RosterInput, options?: RequestOptions): Promise<Roster> {
    return this.http.request({
      method: "POST",
      path: "/api/v1/scheduling/rosters",
      query: { customerId },
      body: input,
      idempotent: true,
      options,
    });
  }

  get(customerId: string, rosterId: string, options?: RequestOptions): Promise<Roster> {
    return this.http.request({
      method: "GET",
      path: `/api/v1/scheduling/rosters/${encodeURIComponent(rosterId)}`,
      query: { customerId },
      options,
    });
  }

  async waitForCompletion(customerId: string, rosterId: string, poll?: PollOptions): Promise<Roster> {
    const intervalMs = poll?.intervalMs ?? 1_500;
    const deadline = Date.now() + (poll?.timeoutMs ?? 120_000);
    while (true) {
      const roster = await this.get(customerId, rosterId, { signal: poll?.signal });
      if (TERMINAL_STATUSES.has(roster.status)) return roster;
      if (Date.now() >= deadline) {
        throw new Error(`Timed out waiting for roster ${rosterId} (last status: ${roster.status}).`);
      }
      await sleep(intervalMs);
    }
  }

  publish(customerId: string, rosterId: string, options?: RequestOptions): Promise<Roster> {
    return this.http.request({
      method: "POST",
      path: `/api/v1/scheduling/rosters/${encodeURIComponent(rosterId)}/publish`,
      query: { customerId },
      idempotent: true,
      options,
    });
  }

  check(customerId: string, input: RosterInput, options?: RequestOptions): Promise<Record<string, unknown>> {
    return this.http.request({
      method: "POST",
      path: "/api/v1/scheduling/checks",
      query: { customerId },
      body: input,
      options,
    });
  }

  findCover(customerId: string, rosterId: string, query: CoverQuery, options?: RequestOptions): Promise<Record<string, unknown>> {
    return this.http.request({
      method: "POST",
      path: `/api/v1/scheduling/rosters/${encodeURIComponent(rosterId)}/cover`,
      query: { customerId },
      body: query,
      options,
    });
  }

  replan(customerId: string, rosterId: string, input: ReplanInput, options?: RequestOptions): Promise<Roster> {
    return this.http.request({
      method: "POST",
      path: `/api/v1/scheduling/rosters/${encodeURIComponent(rosterId)}/replans`,
      query: { customerId },
      body: input,
      idempotent: true,
      options,
    });
  }
}

export class StaffApi {
  constructor(private readonly http: HttpTransport) {}

  listShifts(
    customerId: string,
    params: { from: string; to: string; cursor?: string; limit?: number },
    options?: RequestOptions,
  ): Promise<CursorPage<Record<string, unknown>>> {
    return this.http.request({
      method: "GET",
      path: "/api/v1/scheduling/shifts",
      query: { customerId, from: params.from, to: params.to, cursor: params.cursor, limit: params.limit },
      options,
    });
  }

  listRequests(
    customerId: string,
    params?: { status?: string; cursor?: string; limit?: number },
    options?: RequestOptions,
  ): Promise<CursorPage<Record<string, unknown>>> {
    return this.http.request({
      method: "GET",
      path: "/api/v1/scheduling/requests",
      query: { customerId, status: params?.status, cursor: params?.cursor, limit: params?.limit },
      options,
    });
  }

  decideRequest(
    customerId: string,
    requestId: string,
    input: RequestDecisionInput,
    options?: RequestOptions,
  ): Promise<Record<string, unknown>> {
    return this.http.request({
      method: "POST",
      path: `/api/v1/scheduling/requests/${encodeURIComponent(requestId)}/decision`,
      query: { customerId },
      body: input,
      idempotent: true,
      options,
    });
  }

  listTimeEntries(
    customerId: string,
    params: { from: string; to: string; cursor?: string; limit?: number },
    options?: RequestOptions,
  ): Promise<CursorPage<Record<string, unknown>>> {
    return this.http.request({
      method: "GET",
      path: "/api/v1/scheduling/time-entries",
      query: { customerId, from: params.from, to: params.to, cursor: params.cursor, limit: params.limit },
      options,
    });
  }
}

/** Workspace Scheduling Lab API: CSV/JSON Sandbox Datasets & Deterministic What-If Experiments. */
export class SchedulingLabApi {
  constructor(private readonly http: HttpTransport) {}

  importDataset(workspaceId: string, input: ImportDatasetInput, options?: RequestOptions): Promise<DatasetImportResult> {
    return this.http.request({
      method: "POST",
      path: `/api/v1/workspaces/${encodeURIComponent(workspaceId)}/scheduling/datasets`,
      body: input,
      options,
    });
  }

  validateDataset(
    workspaceId: string,
    input: Omit<ImportDatasetInput, "dryRun">,
    options?: RequestOptions,
  ): Promise<DatasetImportResult> {
    return this.importDataset(workspaceId, { ...input, dryRun: true }, options);
  }

  listDatasets(
    workspaceId: string,
    params?: { page?: number; pageSize?: number },
    options?: RequestOptions,
  ): Promise<OffsetPage<DatasetSummary>> {
    return this.http.request({
      method: "GET",
      path: `/api/v1/workspaces/${encodeURIComponent(workspaceId)}/scheduling/datasets`,
      query: { page: params?.page, pageSize: params?.pageSize },
      options,
    });
  }

  deleteDataset(workspaceId: string, datasetId: string, options?: RequestOptions): Promise<{ deleted: boolean; id: string }> {
    return this.http.request({
      method: "DELETE",
      path: `/api/v1/workspaces/${encodeURIComponent(workspaceId)}/scheduling/datasets/${encodeURIComponent(datasetId)}`,
      options,
    });
  }

  startExperiment(workspaceId: string, input: StartExperimentInput, options?: RequestOptions): Promise<ExperimentView> {
    return this.http.request({
      method: "POST",
      path: `/api/v1/workspaces/${encodeURIComponent(workspaceId)}/scheduling/experiments`,
      body: input,
      options,
    });
  }

  listExperiments(
    workspaceId: string,
    params?: { page?: number; pageSize?: number },
    options?: RequestOptions,
  ): Promise<OffsetPage<ExperimentView>> {
    return this.http.request({
      method: "GET",
      path: `/api/v1/workspaces/${encodeURIComponent(workspaceId)}/scheduling/experiments`,
      query: { page: params?.page, pageSize: params?.pageSize },
      options,
    });
  }

  getExperiment(workspaceId: string, experimentId: string, options?: RequestOptions): Promise<ExperimentView> {
    return this.http.request({
      method: "GET",
      path: `/api/v1/workspaces/${encodeURIComponent(workspaceId)}/scheduling/experiments/${encodeURIComponent(experimentId)}`,
      options,
    });
  }

  async waitForExperiment(
    workspaceId: string,
    experimentId: string,
    poll?: PollOptions,
  ): Promise<ExperimentView> {
    const intervalMs = poll?.intervalMs ?? 1_500;
    const deadline = Date.now() + (poll?.timeoutMs ?? 120_000);
    while (true) {
      const exp = await this.getExperiment(workspaceId, experimentId, { signal: poll?.signal });
      if (TERMINAL_STATUSES.has(exp.status)) return exp;
      if (Date.now() >= deadline) {
        throw new Error(`Timed out waiting for experiment ${experimentId} (last status: ${exp.status}).`);
      }
      await sleep(intervalMs);
    }
  }

  translateWhatIf(
    workspaceId: string,
    input: TranslateWhatIfInput,
    options?: RequestOptions,
  ): Promise<TranslateWhatIfResult> {
    return this.http.request({
      method: "POST",
      path: `/api/v1/workspaces/${encodeURIComponent(workspaceId)}/scheduling/experiments/translate-what-if`,
      body: input,
      options,
    });
  }

  promoteScenario(
    workspaceId: string,
    experimentId: string,
    scenarioId: string,
    input?: PromoteScenarioInput,
    options?: RequestOptions,
  ): Promise<PromoteScenarioResult> {
    return this.http.request({
      method: "POST",
      path: `/api/v1/workspaces/${encodeURIComponent(workspaceId)}/scheduling/experiments/${encodeURIComponent(experimentId)}/scenarios/${encodeURIComponent(scenarioId)}/promote`,
      body: input ?? {},
      options,
    });
  }
}
