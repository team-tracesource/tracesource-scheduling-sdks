import { randomUUID } from "node:crypto";
import { TraceSourceError } from "./errors.js";
import type { ClientOptions, RequestOptions } from "./types.js";

const RETRYABLE_STATUSES = new Set([429, 502, 503, 504]);

export interface HttpRequestConfig {
  method: "GET" | "POST" | "PUT" | "DELETE";
  path: string;
  query?: Record<string, string | number | boolean | undefined>;
  body?: unknown;
  idempotent?: boolean;
  options?: RequestOptions;
}

export class HttpTransport {
  private readonly baseUrl: string;
  private readonly apiKey: string;
  private readonly timeoutMs: number;
  private readonly maxRetries: number;
  private readonly fetchImpl: typeof globalThis.fetch;

  constructor(options: ClientOptions) {
    if (!options.apiKey?.trim()) {
      throw new Error("TraceSourceSchedulingClient requires a non-empty apiKey.");
    }
    this.apiKey = options.apiKey.trim();
    this.baseUrl = (options.baseUrl ?? "https://api.tracesource.co").replace(/\/+$/, "");
    this.timeoutMs = options.timeoutMs ?? 30_000;
    this.maxRetries = options.maxRetries ?? 2;
    this.fetchImpl = options.fetch ?? globalThis.fetch;
  }

  public async request<T>(config: HttpRequestConfig): Promise<T> {
    const url = this.buildUrl(config.path, config.query);
    const headers: Record<string, string> = {
      Authorization: `Bearer ${this.apiKey}`,
      Accept: "application/json",
    };

    if (config.body !== undefined) {
      headers["Content-Type"] = "application/json";
    }
    if (config.idempotent) {
      headers["Idempotency-Key"] = config.options?.idempotencyKey ?? randomUUID();
    } else if (config.options?.idempotencyKey) {
      headers["Idempotency-Key"] = config.options.idempotencyKey;
    }

    const serializedBody = config.body !== undefined ? JSON.stringify(config.body) : undefined;
    let attempt = 0;

    while (true) {
      const controller = new AbortController();
      const timer = setTimeout(() => controller.abort(), this.timeoutMs);
      const externalSignal = config.options?.signal;
      const onExternalAbort = () => controller.abort();
      if (externalSignal) {
        if (externalSignal.aborted) controller.abort();
        else externalSignal.addEventListener("abort", onExternalAbort, { once: true });
      }

      try {
        const res = await this.fetchImpl(url, {
          method: config.method,
          headers,
          body: serializedBody,
          signal: controller.signal,
        });

        const retryAfter = parseRetryAfter(res.headers.get("retry-after"));
        if (RETRYABLE_STATUSES.has(res.status) && attempt < this.maxRetries) {
          attempt++;
          const backoffMs = retryAfter !== undefined
            ? Math.min(retryAfter * 1000, 10_000)
            : Math.min(250 * 2 ** (attempt - 1), 4_000);
          await sleep(backoffMs);
          continue;
        }

        if (res.status === 204) {
          return undefined as T;
        }

        const rawText = await res.text();
        const parsed = rawText ? safeJsonParse(rawText) : undefined;

        if (!res.ok) {
          const errObj = asRecord(parsed)?.error ?? asRecord(parsed);
          const errRec = asRecord(errObj);
          const code = typeof errRec?.code === "string" ? errRec.code : `HTTP_${res.status}`;
          const message =
            typeof errRec?.message === "string"
              ? errRec.message
              : typeof asRecord(parsed)?.message === "string"
                ? (asRecord(parsed)!.message as string)
                : `TraceSource API request failed with HTTP ${res.status}`;
          throw new TraceSourceError({
            status: res.status,
            code,
            message,
            details: errRec?.details ?? errRec?.errors ?? parsed,
            requestId: res.headers.get("x-request-id") ?? undefined,
            retryAfterSeconds: retryAfter,
          });
        }

        const rec = asRecord(parsed);
        if (rec && "data" in rec) {
          return rec.data as T;
        }
        return parsed as T;
      } finally {
        clearTimeout(timer);
        externalSignal?.removeEventListener("abort", onExternalAbort);
      }
    }
  }

  private buildUrl(
    path: string,
    query?: Record<string, string | number | boolean | undefined>,
  ): string {
    const normalized = path.startsWith("/") ? path : `/${path}`;
    const url = new URL(`${this.baseUrl}${normalized}`);
    if (query) {
      for (const [k, v] of Object.entries(query)) {
        if (v !== undefined && v !== null) {
          url.searchParams.set(k, String(v));
        }
      }
    }
    return url.toString();
  }
}

function asRecord(value: unknown): Record<string, unknown> | undefined {
  return value !== null && typeof value === "object" && !Array.isArray(value)
    ? (value as Record<string, unknown>)
    : undefined;
}

function safeJsonParse(text: string): unknown {
  try {
    return JSON.parse(text);
  } catch {
    return { message: text };
  }
}

function parseRetryAfter(value: string | null): number | undefined {
  if (!value) return undefined;
  const n = Number(value);
  return Number.isFinite(n) && n >= 0 ? n : undefined;
}

export function sleep(ms: number): Promise<void> {
  return new Promise((resolve) => setTimeout(resolve, ms));
}
