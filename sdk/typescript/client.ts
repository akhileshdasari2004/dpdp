/**
 * Zero-dependency client for a self-hosted GDPR Shield server. Server-side use only: the client key is a secret.
 *
 * Offsets returned by the API are Unicode code points, not UTF-16 units. Use `sliceByCodePoints` or
 * `toUtf16Offset` before indexing a JavaScript string with them.
 *
 * No error raised here carries request text, response text or the API key.
 */

export const DEFAULT_BASE_URL = "http://127.0.0.1:8080";
const MAX_RETRY_WAIT_S = 60;

// types ----------------------------------------------------------------------------------------------------------
export type Decision = "allow" | "mask" | "block";
export type Language = "en" | "de" | "fr";
export type PolicyName = "active" | "standard" | "strict";
export type Style = "numbered" | "label";
export type Operation = "detect" | "redact" | "check";

export interface PolicyRef {
  name: PolicyName;
  /** null or absent for a built-in profile (batch responses leave it out). */
  version?: number | null;
  sha256: string;
  mode: "enforce" | "monitor";
}

export interface Entity {
  type: string;
  start: number;
  end: number;
  score: number;
  source: string;
  action: Decision;
}

export interface ItemResult {
  language: Language;
  language_source: "request" | "auto";
  decision: Decision;
  entity_counts: Record<string, number>;
  action_counts: Record<string, number>;
}

interface Envelope {
  request_id: string;
  policy: PolicyRef;
  processing_ms: number;
}

export type DetectResult = Envelope & ItemResult & { entities: Entity[] };
export type RedactResult = Envelope & ItemResult & { entities: Entity[]; redacted_text: string };
export type CheckResult = Envelope & ItemResult & { blocking_types: string[]; masking_types: string[] };

export interface BatchItem {
  id: string;
  text: string;
  language?: Language | "auto";
}

export type BatchItemResult = ItemResult & {
  id: string;
  entities?: Entity[];
  redacted_text?: string;
  blocking_types?: string[];
  masking_types?: string[];
};

export type BatchResult = Envelope & { operation: Operation; decision: Decision; results: BatchItemResult[] };

export interface Capabilities {
  languages: string[];
  entity_types: string[];
  operations: string[];
  policies: PolicyName[];
  redaction_styles: Style[];
  decisions: Decision[];
  offsets: string;
  reversible: boolean;
  limits: {
    max_text_chars: number;
    max_batch_items: number;
    max_batch_chars: number;
    max_body_bytes: number;
    rate_limit_per_minute: number;
  };
  ner_model_attached: boolean;
}

export interface ChatMessage {
  role: "system" | "user" | "assistant";
  content: string;
}

export interface ChatResult {
  id: string;
  model: string;
  content: string;
  finish_reason: string;
  request_id: string | null;
  /** "mock" means a simulated reply; no model was used. */
  provider: string | null;
  policy_version: number | null;
  mode: string | null;
  entity_counts: Record<string, number>;
}

// errors ---------------------------------------------------------------------------------------------------------
export interface ErrorInfo {
  status?: number;
  requestId?: string;
}

export class GdprShieldError extends Error {
  readonly code: string;
  readonly status: number | undefined;
  readonly requestId: string | undefined;

  constructor(code: string, info: ErrorInfo = {}) {
    super([code, info.status && `status=${info.status}`, info.requestId && `request_id=${info.requestId}`]
      .filter(Boolean).join(" "));
    this.name = new.target.name;
    this.code = code;
    this.status = info.status;
    this.requestId = info.requestId;
  }
}

/** The client was set up in a way that is missing or unsafe. */
export class ConfigurationError extends GdprShieldError {}
/** The server answered with an error not covered by a subclass. */
export class ApiError extends GdprShieldError {}
/** 401 or 403. */
export class AuthenticationError extends ApiError {}

export class ValidationError extends ApiError {
  readonly fields: string[];

  constructor(code: string, info: ErrorInfo = {}, fields: string[] = []) {
    super(code, info);
    this.fields = fields;
  }
}

export class RateLimitError extends ApiError {
  /** Seconds to wait before sending again. */
  readonly retryAfter: number | undefined;

  constructor(code: string, info: ErrorInfo = {}, retryAfter?: number) {
    super(code, info);
    this.retryAfter = retryAfter;
  }
}

/** 502, 503 or 504. */
export class ServiceUnavailableError extends ApiError {}

/** The policy decision is block. Do not forward or store the original text. */
export class BlockedByPolicyError extends GdprShieldError {
  readonly entityCounts: Record<string, number>;

  constructor(code = "blocked_by_policy", info: ErrorInfo = {}, entityCounts: Record<string, number> = {}) {
    super(code, info);
    this.entityCounts = entityCounts;
  }
}

export class TransportError extends GdprShieldError {}
export class RequestTimeoutError extends TransportError {}
export class ResponseError extends GdprShieldError {}

// helpers --------------------------------------------------------------------------------------------------------
/** UTF-16 index of a code point offset. */
export function toUtf16Offset(text: string, codePointOffset: number): number {
  let index = 0;
  for (let count = 0; count < codePointOffset; count += 1) {
    const point = text.codePointAt(index);
    if (point === undefined) throw new RangeError("offset is past the end of the text");
    index += point > 0xffff ? 2 : 1;
  }
  return index;
}

/** The part of `text` between two code point offsets, as returned by the API. */
export function sliceByCodePoints(text: string, start: number, end: number): string {
  return Array.from(text).slice(start, end).join("");
}

/** Return the result, or throw `BlockedByPolicyError`. Anything other than allow or mask is refused. */
export function raiseIfBlocked<T extends CheckResult | DetectResult | RedactResult | BatchResult>(result: T): T {
  const items: ItemResult[] = "results" in result ? result.results : [result];
  const permitted = (decision: string) => decision === "allow" || decision === "mask";
  if (permitted(result.decision) && items.every((item) => permitted(item.decision))) return result;
  const counts: Record<string, number> = {};
  for (const item of items) {
    for (const [type, count] of Object.entries(item.entity_counts)) counts[type] = (counts[type] ?? 0) + count;
  }
  throw new BlockedByPolicyError("blocked_by_policy", { requestId: result.request_id }, counts);
}

function isLoopback(hostname: string): boolean {
  return hostname === "localhost" || hostname === "[::1]" || /^127\.\d{1,3}\.\d{1,3}\.\d{1,3}$/.test(hostname);
}

function checkBaseUrl(baseUrl: string, allowInsecure: boolean): string {
  let url: URL | undefined;
  try {
    url = new URL(baseUrl);
  } catch {
    url = undefined;
  }
  if (!url || !["http:", "https:"].includes(url.protocol) || url.username || url.password || url.search || url.hash) {
    throw new ConfigurationError("base_url_invalid");
  }
  // Request text and the API key would cross the network in clear.
  if (url.protocol === "http:" && !allowInsecure && !isLoopback(url.hostname)) {
    throw new ConfigurationError("insecure_base_url");
  }
  return url.href.replace(/\/+$/, "");
}

type Json = Record<string, any>;

const isObject = (value: unknown): value is Json => typeof value === "object" && value !== null && !Array.isArray(value);
const token = (value: unknown): string | undefined =>
  typeof value === "string" && /^[A-Za-z0-9._:[\]-]{1,128}$/.test(value) ? value : undefined;

function need(condition: unknown): void {
  if (!condition) throw new ResponseError("invalid_response", { status: 200 });
}

function needItem(row: unknown, operation: Operation): void {
  need(isObject(row));
  const item = row as Json;
  need(["allow", "mask", "block"].includes(item.decision) && isObject(item.entity_counts));
  if (operation === "check") need(Array.isArray(item.blocking_types) && Array.isArray(item.masking_types));
  else need(Array.isArray(item.entities));
  if (operation === "redact") need(typeof item.redacted_text === "string");
}

function single<T>(operation: Operation): (data: Json) => T {
  return (data) => {
    needItem(data, operation);
    need(typeof data.request_id === "string" && isObject(data.policy));
    return data as T;
  };
}

function errorFrom(status: number, data: unknown, headers: Headers): GdprShieldError {
  const error: Json = isObject(data) && isObject(data.error) ? data.error : {};
  const code = typeof error.code === "string" && /^[a-z0-9_]{1,64}$/.test(error.code) ? error.code : "http_error";
  const info = { status, requestId: token(error.request_id) ?? token(headers.get("x-gds-request-id")) };
  if (code === "blocked_by_policy" || code === "provider_reply_blocked") {
    const counts = Object.entries(isObject(error.entity_counts) ? error.entity_counts : {})
      .filter(([type, count]) => token(type) && Number.isInteger(count));
    return new BlockedByPolicyError(code, info, Object.fromEntries(counts) as Record<string, number>);
  }
  if (status === 401 || status === 403) return new AuthenticationError(code, info);
  if (status === 429) {
    const wait = Number(error.retry_after_s ?? headers.get("retry-after") ?? NaN);
    return new RateLimitError(code, info, Number.isFinite(wait) ? Math.max(0, wait) : undefined);
  }
  if (status === 502 || status === 503 || status === 504) return new ServiceUnavailableError(code, info);
  if ([400, 411, 413, 415, 422].includes(status)) {
    const fields = Array.isArray(error.fields) ? error.fields.filter((field: unknown) => token(field)) : [];
    return new ValidationError(code, info, fields);
  }
  return new ApiError(code, info);
}

// client ---------------------------------------------------------------------------------------------------------
export interface ClientOptions {
  /** Defaults to the environment variable GDS_CLIENT_API_KEY. */
  apiKey?: string;
  baseUrl?: string;
  /** Privacy calls. */
  timeoutMs?: number;
  chatTimeoutMs?: number;
  /** Off by default, because a retry sends the text again. */
  maxRetries?: number;
  /** Permit plain http to a host that is not loopback. */
  allowInsecure?: boolean;
  fetch?: typeof fetch;
}

export interface CallOptions {
  timeoutMs?: number;
}

export interface TextOptions extends CallOptions {
  language?: Language | "auto";
  policy?: PolicyName;
}

export class GdprShield {
  readonly baseUrl: string;
  readonly #apiKey: string;
  readonly #fetch: typeof fetch;
  readonly #timeoutMs: number;
  readonly #chatTimeoutMs: number;
  readonly #maxRetries: number;

  constructor(options: ClientOptions = {}) {
    const key = options.apiKey ?? globalThis.process?.env.GDS_CLIENT_API_KEY ?? "";
    if (!key) throw new ConfigurationError("api_key_missing");
    // A bad header value would be quoted in the error that fetch raises.
    if (!/^[!-~]+$/.test(key)) throw new ConfigurationError("api_key_invalid_characters");
    this.#apiKey = key;
    this.baseUrl = checkBaseUrl(options.baseUrl ?? DEFAULT_BASE_URL, options.allowInsecure ?? false);
    this.#fetch = options.fetch ?? fetch;
    this.#timeoutMs = options.timeoutMs ?? 10_000;
    this.#chatTimeoutMs = options.chatTimeoutMs ?? 60_000;
    this.#maxRetries = Math.max(0, Math.trunc(options.maxRetries ?? 0));
  }

  detect(text: string, options: TextOptions = {}): Promise<DetectResult> {
    const { timeoutMs, ...fields } = options;
    return this.#call("POST", "/v1/privacy/detect", { text, ...fields }, timeoutMs, single<DetectResult>("detect"));
  }

  /** Replace every mask and block span. The replacement cannot be reversed. */
  redact(text: string, options: TextOptions & { style?: Style } = {}): Promise<RedactResult> {
    const { timeoutMs, ...fields } = options;
    return this.#call("POST", "/v1/privacy/redact", { text, ...fields }, timeoutMs, single<RedactResult>("redact"));
  }

  /** Decision only. Pass the result to `raiseIfBlocked` to fail closed. */
  check(text: string, options: TextOptions = {}): Promise<CheckResult> {
    const { timeoutMs, ...fields } = options;
    return this.#call("POST", "/v1/privacy/check", { text, ...fields }, timeoutMs, single<CheckResult>("check"));
  }

  /** A plain string gets its position as its id. */
  batch(
    operation: Operation,
    items: (string | BatchItem)[],
    options: CallOptions & { policy?: PolicyName; style?: Style } = {},
  ): Promise<BatchResult> {
    const { timeoutMs, ...fields } = options;
    const payload = items.map((item, index) => (typeof item === "string" ? { id: String(index), text: item } : item));
    return this.#call("POST", "/v1/privacy/batch", { operation, items: payload, ...fields }, timeoutMs, (data) => {
      need(typeof data.request_id === "string" && isObject(data.policy) && Array.isArray(data.results));
      need(["allow", "mask", "block"].includes(data.decision));
      for (const row of data.results) needItem(row, operation);
      return data as BatchResult;
    });
  }

  capabilities(options: CallOptions = {}): Promise<Capabilities> {
    return this.#call("GET", "/v1/privacy/capabilities", undefined, options.timeoutMs, (data) => {
      need(Array.isArray(data.entity_types) && isObject(data.limits));
      return data as Capabilities;
    });
  }

  /** True when the process answers. Sends no API key. */
  health(options: CallOptions = {}): Promise<boolean> {
    return this.#call("GET", "/health", undefined, options.timeoutMs, (data) => data.status === "ok", false);
  }

  /** False when the server says it cannot serve a request (503). Connection problems throw. */
  async ready(options: CallOptions = {}): Promise<boolean> {
    try {
      return await this.#call("GET", "/ready", undefined, options.timeoutMs, (data) => data.status === "ready", false);
    } catch (error) {
      if (error instanceof ServiceUnavailableError) return false;
      throw error;
    }
  }

  /**
   * OpenAI-style chat through the gateway. The server masks before calling the provider.
   * Throws `BlockedByPolicyError` when the request (422) or the provider reply (502) is blocked.
   */
  chat(
    messages: ChatMessage[],
    options: CallOptions & { model?: string; language?: Language } = {},
  ): Promise<ChatResult> {
    const body = { model: options.model ?? "gds-mock", messages, language: options.language };
    return this.#call("POST", "/v1/chat/completions", body, options.timeoutMs ?? this.#chatTimeoutMs, (data, headers) => {
      const choice = data.choices?.[0];
      need(typeof choice?.message?.content === "string");
      const version = headers.get("x-gds-policy-version") ?? "";
      const counts = (headers.get("x-gds-entities") ?? "none")
        .split(",")
        .map((part) => part.split(":"))
        .filter((pair) => /^\d+$/.test(pair[1] ?? ""))
        .map(([type, count]) => [type, Number(count)]);
      return {
        id: data.id,
        model: data.model,
        content: choice.message.content,
        finish_reason: choice.finish_reason,
        request_id: headers.get("x-gds-request-id"),
        provider: headers.get("x-gds-provider"),
        policy_version: /^\d+$/.test(version) ? Number(version) : null,
        mode: headers.get("x-gds-mode"),
        entity_counts: Object.fromEntries(counts),
      };
    });
  }

  async #call<T>(
    method: string,
    path: string,
    body: unknown,
    timeoutMs: number | undefined,
    parse: (data: Json, headers: Headers) => T,
    auth = true,
  ): Promise<T> {
    const headers: Record<string, string> = { Accept: "application/json" };
    if (auth) headers.Authorization = `Bearer ${this.#apiKey}`;
    let payload: string | undefined;
    if (body !== undefined) {
      headers["Content-Type"] = "application/json";
      payload = JSON.stringify(body);
    }
    for (let attempt = 0; ; attempt += 1) {
      try {
        return await this.#once(method, path, headers, payload, timeoutMs ?? this.#timeoutMs, parse);
      } catch (error) {
        const retryable =
          error instanceof RateLimitError || error instanceof ServiceUnavailableError || error instanceof TransportError;
        if (!retryable || attempt >= this.#maxRetries) throw error;
        const wait = (error instanceof RateLimitError ? error.retryAfter : undefined) ?? 0.5 * 2 ** attempt;
        if (wait > MAX_RETRY_WAIT_S) throw error;
        await new Promise((resolve) => setTimeout(resolve, wait * 1000));
      }
    }
  }

  async #once<T>(
    method: string,
    path: string,
    headers: Record<string, string>,
    body: string | undefined,
    timeoutMs: number,
    parse: (data: Json, headers: Headers) => T,
  ): Promise<T> {
    let response: Response;
    let text: string;
    try {
      // Redirects are not followed, so text is never resent to another address.
      response = await this.#fetch(this.baseUrl + path, {
        method,
        headers,
        body,
        redirect: "manual",
        signal: AbortSignal.timeout(timeoutMs),
      });
      text = await response.text();
    } catch (error) {
      // The original error is dropped on purpose: it can quote the request.
      if ((error as Error)?.name === "TimeoutError") throw new RequestTimeoutError("timeout");
      throw new TransportError("transport_error");
    }
    let data: unknown;
    try {
      data = JSON.parse(text);
    } catch {
      data = undefined;
    }
    if (response.status !== 200) throw errorFrom(response.status, data, response.headers);
    need(isObject(data));
    return parse(data as Json, response.headers);
  }
}
