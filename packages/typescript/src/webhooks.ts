import { createHmac, timingSafeEqual } from "node:crypto";

export interface VerifyWebhookOptions {
  /** Raw UTF-8 request body string or Buffer (never parsed/re-serialized JSON). */
  payload: string | Buffer;
  /** Request headers (case-insensitive lookup for `webhook-id`, `webhook-timestamp`, `webhook-signature`). */
  headers: Record<string, string | string[] | undefined>;
  /** Signing secret returned when the webhook was created or rotated. */
  secret: string;
  /** Maximum allowed timestamp skew in seconds. Defaults to 300 (5 minutes). Set 0 to disable. */
  toleranceSeconds?: number;
  /** Current Unix timestamp in seconds (for deterministic testing). */
  nowSeconds?: number;
}

export interface VerifiedWebhook {
  deliveryId: string;
  timestamp: number;
}

function getHeader(
  headers: Record<string, string | string[] | undefined>,
  name: string,
): string | undefined {
  const lower = name.toLowerCase();
  for (const [k, v] of Object.entries(headers)) {
    if (k.toLowerCase() === lower) {
      return Array.isArray(v) ? v[0] : v;
    }
  }
  return undefined;
}

/** Computes a Standard Webhooks `v1,<base64>` HMAC-SHA256 signature matching TraceSource Api. */
export function signWebhookPayload(
  deliveryId: string,
  timestamp: number,
  payload: string | Buffer,
  secret: string,
): string {
  const body = typeof payload === "string" ? payload : payload.toString("utf8");
  const signed = `${deliveryId}.${timestamp}.${body}`;
  const digest = createHmac("sha256", secret).update(signed, "utf8").digest("base64");
  return `v1,${digest}`;
}

/**
 * Verifies a TraceSource webhook delivery (`webhook-id`, `webhook-timestamp`, `webhook-signature`)
 * using constant-time HMAC-SHA256 comparison and replay-window checking.
 */
export function verifyWebhookSignature(options: VerifyWebhookOptions): VerifiedWebhook {
  const deliveryId = getHeader(options.headers, "webhook-id")?.trim();
  const rawTs = getHeader(options.headers, "webhook-timestamp")?.trim();
  const rawSig = getHeader(options.headers, "webhook-signature")?.trim();

  if (!deliveryId || !rawTs || !rawSig) {
    throw new Error("Missing required webhook headers (webhook-id, webhook-timestamp, webhook-signature).");
  }

  const timestamp = Number(rawTs);
  if (!Number.isInteger(timestamp) || timestamp <= 0) {
    throw new Error("Invalid webhook-timestamp header.");
  }

  const tolerance = options.toleranceSeconds ?? 300;
  if (tolerance > 0) {
    const now = options.nowSeconds ?? Math.floor(Date.now() / 1000);
    if (Math.abs(now - timestamp) > tolerance) {
      throw new Error(`Webhook timestamp ${timestamp} is outside the ${tolerance}s tolerance window.`);
    }
  }

  const expected = signWebhookPayload(deliveryId, timestamp, options.payload, options.secret);
  const expectedBuf = Buffer.from(expected, "utf8");

  const candidates = rawSig.split(/\s+/).filter(Boolean);
  for (const candidate of candidates) {
    if (!candidate.startsWith("v1,")) continue;
    const candidateBuf = Buffer.from(candidate, "utf8");
    if (candidateBuf.length === expectedBuf.length && timingSafeEqual(candidateBuf, expectedBuf)) {
      return { deliveryId, timestamp };
    }
  }

  throw new Error("Webhook signature verification failed.");
}
