// Run with: node --test client.test.ts   (Node 24, stubbed fetch, no server needed)
import assert from "node:assert/strict";
import { test } from "node:test";
import { inspect } from "node:util";

import {
  ApiError,
  AuthenticationError,
  BlockedByPolicyError,
  ConfigurationError,
  GdprShield,
  RateLimitError,
  RequestTimeoutError,
  ResponseError,
  ServiceUnavailableError,
  TransportError,
  ValidationError,
  raiseIfBlocked,
  sliceByCodePoints,
  toUtf16Offset,
} from "./client.ts";
import type { ClientOptions } from "./client.ts";

const KEY = "stub-key";
const CANARY = "canary-text-7391";

type Call = { url: string; init: RequestInit };

function stub(respond: (call: Call) => Response | Promise<Response>, options: ClientOptions = {}) {
  const calls: Call[] = [];
  const fakeFetch = (async (url: string, init: RequestInit) => {
    calls.push({ url, init });
    return respond({ url, init });
  }) as unknown as typeof fetch;
  return { calls, shield: new GdprShield({ apiKey: KEY, fetch: fakeFetch, ...options }) };
}

const json = (status: number, body: unknown, headers: Record<string, string> = {}) =>
  new Response(JSON.stringify(body), { status, headers });

const item = (decision: string) => ({ decision, entity_counts: decision === "block" ? { CREDIT_CARD: 1 } : {} });
const envelope = { request_id: "req-1", policy: { name: "active", sha256: "s", mode: "enforce" } };

function clean(error: unknown): boolean {
  const shown = inspect(error, { depth: 5 }) + JSON.stringify(error);
  assert.ok(!shown.includes(CANARY), "error quotes the text");
  assert.ok(!shown.includes(KEY), "error quotes the key");
  return true;
}

test("code point offsets are converted after an emoji", () => {
  // Python gives len("\u{1F600} mail ") == 7, so the API would report start 7 for the address.
  const text = "\u{1F600} mail anna@example.org today";
  const start = 7;
  const end = start + "anna@example.org".length;
  assert.equal(sliceByCodePoints(text, start, end), "anna@example.org");
  assert.notEqual(text.slice(start, end), "anna@example.org");
  assert.equal(text.slice(toUtf16Offset(text, start), toUtf16Offset(text, end)), "anna@example.org");
  assert.throws(() => toUtf16Offset("a", 5), RangeError);
});

test("requests carry the key, the body and no redirect following", async () => {
  const { shield, calls } = stub(() =>
    json(200, { ...envelope, ...item("allow"), blocking_types: [], masking_types: [] }));
  await shield.check("hello", { language: "en", policy: "strict" });
  const [{ url, init }] = calls;
  assert.equal(url, "http://127.0.0.1:8080/v1/privacy/check");
  assert.equal((init.headers as Record<string, string>).Authorization, `Bearer ${KEY}`);
  assert.deepEqual(JSON.parse(init.body as string), { text: "hello", language: "en", policy: "strict" });
  assert.equal(init.redirect, "manual");
  assert.ok(init.signal instanceof AbortSignal);
});

test("health sends no key; ready is false on 503", async () => {
  const health = stub(() => json(200, { status: "ok" }));
  assert.equal(await health.shield.health(), true);
  assert.equal((health.calls[0].init.headers as Record<string, string>).Authorization, undefined);
  assert.equal(await stub(() => json(503, { status: "not_ready" })).shield.ready(), false);
});

test("batch gives strings their position as id and fails closed on block", async () => {
  const { shield, calls } = stub(() => json(200, {
    ...envelope, operation: "redact", decision: "block",
    results: [{ id: "0", ...item("block"), entities: [], redacted_text: "[CREDIT_CARD_1]" }],
  }));
  const result = await shield.batch("redact", ["x"]);
  assert.deepEqual(JSON.parse(calls[0].init.body as string).items, [{ id: "0", text: "x" }]);
  assert.throws(() => raiseIfBlocked(result), (error: unknown) =>
    error instanceof BlockedByPolicyError && error.entityCounts.CREDIT_CARD === 1 && error.requestId === "req-1");
});

test("raiseIfBlocked passes allow and mask through", () => {
  for (const decision of ["allow", "mask"]) {
    const result = { ...envelope, ...item(decision) } as never;
    assert.equal(raiseIfBlocked(result), result);
  }
  assert.throws(() => raiseIfBlocked({ ...envelope, ...item("unknown") } as never), BlockedByPolicyError);
});

test("chat reads the gateway headers", async () => {
  const { shield } = stub(() => json(200,
    { id: "chatcmpl-1", model: "gds-mock", choices: [{ message: { content: "ok" }, finish_reason: "stop" }] },
    { "x-gds-request-id": "r1", "x-gds-provider": "mock", "x-gds-policy-version": "2",
      "x-gds-entities": "EMAIL_ADDRESS:1,PERSON:2" }));
  const result = await shield.chat([{ role: "user", content: "hi" }]);
  assert.equal(result.provider, "mock");
  assert.equal(result.policy_version, 2);
  assert.deepEqual(result.entity_counts, { EMAIL_ADDRESS: 1, PERSON: 2 });
});

test("error statuses map to the error classes", async () => {
  const cases: [number, object, new (...args: never[]) => Error][] = [
    [401, { code: "unauthorised" }, AuthenticationError],
    [403, { code: "forbidden" }, AuthenticationError],
    [400, { code: "invalid_request", fields: ["body.text"] }, ValidationError],
    [413, { code: "request_too_large" }, ValidationError],
    [422, { code: "blocked_by_policy", entity_counts: { CREDIT_CARD: 1 } }, BlockedByPolicyError],
    [502, { code: "provider_reply_blocked" }, BlockedByPolicyError],
    [503, { code: "detection_unavailable", request_id: "r9" }, ServiceUnavailableError],
    [404, { code: `Echo of ${CANARY}` }, ApiError],
    [307, {}, ApiError],
  ];
  for (const [status, error, type] of cases) {
    const { shield, calls } = stub(() => json(status, { error }));
    await assert.rejects(shield.detect(CANARY), (thrown: unknown) => {
      assert.ok(thrown instanceof type, `${status} gave ${(thrown as Error).name}`);
      return clean(thrown);
    });
    assert.equal(calls.length, 1);
  }
});

test("rate limit carries retryAfter and is retried only when asked", async () => {
  const respond = () => json(429, { error: { code: "rate_limited", retry_after_s: 0 } });
  const plain = stub(respond);
  await assert.rejects(plain.shield.check(CANARY), (error: unknown) =>
    error instanceof RateLimitError && error.retryAfter === 0 && clean(error));
  assert.equal(plain.calls.length, 1);
  const opted = stub(respond, { maxRetries: 2 });
  await assert.rejects(opted.shield.check("x"), RateLimitError);
  assert.equal(opted.calls.length, 3);
});

test("transport errors and timeouts do not keep the request", async () => {
  const broken = stub(() => { throw new TypeError(`fetch failed ${KEY} ${CANARY}`); });
  await assert.rejects(broken.shield.detect(CANARY), (error: unknown) =>
    error instanceof TransportError && !("cause" in error) && clean(error));
  const slow = stub(({ init }) => new Promise((_, reject) => {
    const timer = setTimeout(() => {}, 1000); // keeps the loop alive; the timeout signal does not
    init.signal!.addEventListener("abort", () => { clearTimeout(timer); reject(init.signal!.reason); });
  }));
  await assert.rejects(slow.shield.detect(CANARY, { timeoutMs: 20 }), (error: unknown) =>
    error instanceof RequestTimeoutError && clean(error));
});

test("a success response with the wrong shape is refused", async () => {
  for (const body of [{}, { ...envelope, ...item("maybe"), entities: [] }, { ...envelope, ...item("allow") }]) {
    await assert.rejects(stub(() => json(200, body)).shield.detect("x"), ResponseError);
  }
  await assert.rejects(stub(() => new Response("<html>")).shield.detect("x"), ResponseError);
});

test("unsafe settings are refused and the key is not shown", () => {
  for (const baseUrl of ["http://gateway.example.org", "http://10.0.0.5", "http://127.0.0.1.example.org",
    "ftp://127.0.0.1", "http://user:pw@127.0.0.1", "nonsense"]) { // pragma: allowlist secret
    assert.throws(() => new GdprShield({ apiKey: KEY, baseUrl }), ConfigurationError, baseUrl);
  }
  for (const baseUrl of ["http://127.0.0.1:8080/", "http://localhost:8080", "http://[::1]:8080",
    "https://gateway.example.org"]) {
    assert.ok(!new GdprShield({ apiKey: KEY, baseUrl }).baseUrl.endsWith("/"));
  }
  new GdprShield({ apiKey: KEY, baseUrl: "http://gateway.example.org", allowInsecure: true });
  assert.throws(() => new GdprShield({ apiKey: "" }), ConfigurationError);
  assert.throws(() => new GdprShield({ apiKey: "bad\nkey" }), ConfigurationError); // pragma: allowlist secret
  assert.ok(!inspect(new GdprShield({ apiKey: KEY })).includes(KEY));
});
