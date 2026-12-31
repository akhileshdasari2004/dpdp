// Standalone privacy API and gateway from Node 24, with no build step. Synthetic data only.
//   export GDS_CLIENT_API_KEY=...   # the key the server was started with
//   node examples/node_app.ts
import {
  BlockedByPolicyError,
  DEFAULT_BASE_URL,
  GdprShield,
  GdprShieldError,
  raiseIfBlocked,
  sliceByCodePoints,
} from "../sdk/typescript/client.ts";

const TEXT = "\u{1F4E7} Please write to anna.schmidt@example.org about IBAN GB29 NWBK 6016 1331 9268 19.";

async function main(): Promise<void> {
  const shield = new GdprShield({ baseUrl: process.env.GDS_BASE_URL ?? DEFAULT_BASE_URL, timeoutMs: 10_000 });

  console.log("ready:", await shield.ready());
  const capabilities = await shield.capabilities();
  console.log("languages:", capabilities.languages.join(", "), "| policies:", capabilities.policies.join(", "));

  const detected = await shield.detect(TEXT, { language: "en" });
  for (const entity of detected.entities) {
    // Offsets are code points. TEXT.slice() would be off by one after the emoji.
    console.log(`  ${entity.type.padEnd(14)} ${entity.action.padEnd(5)} ${sliceByCodePoints(TEXT, entity.start, entity.end)}`);
  }

  console.log("redacted:", (await shield.redact(TEXT, { language: "en" })).redacted_text);

  const batch = await shield.batch("check", ["The meeting is at ten.", "Card 4111 1111 1111 1111"]);
  console.log("batch decisions:", batch.results.map((item) => item.decision).join(", "));

  try {
    raiseIfBlocked(await shield.check("Card 4111 1111 1111 1111", { language: "en" }));
  } catch (error) {
    if (!(error instanceof BlockedByPolicyError)) throw error;
    console.log("stopped before use:", error.entityCounts);
  }

  const reply = await shield.chat([{ role: "user", content: "Draft a reply to anna.schmidt@example.org." }]);
  console.log(`provider=${reply.provider} request_id=${reply.request_id}`);
  console.log(reply.content);
}

main().catch((error) => {
  // Client errors carry a code and a request id, never text or the key.
  console.error("GDPR Shield call failed:", error instanceof GdprShieldError ? error.message : error);
  process.exitCode = 1;
});
