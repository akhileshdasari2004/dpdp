// Copies the static export into gds/static, which the gateway serves at /ui.
// Refuses to publish a page with an inline script: the pages' Content-Security-Policy would block it.
import { cpSync, existsSync, readdirSync, readFileSync, rmSync } from "node:fs";
import { fileURLToPath } from "node:url";

const out = fileURLToPath(new URL("../out/", import.meta.url));
const dest = fileURLToPath(new URL("../../gds/static/", import.meta.url));
const PAGES = ["index.html", "landing.html", "demo.html"];

for (const page of PAGES) {
  const html = readFileSync(out + page, "utf8");
  for (const [, attributes, body] of html.matchAll(/<script\b([^>]*)>([\s\S]*?)<\/script>/g)) {
    if (body.trim() && !attributes.includes('type="application/json"')) {
      throw new Error(page + " has an inline script, which its Content-Security-Policy blocks");
    }
  }
}

// Only build output is removed; chunk names change between builds.
rmSync(dest + "_next", { recursive: true, force: true });
for (const name of [...PAGES, "style.css", "theme.js", "architecture.svg", "_next"]) {
  if (existsSync(out + name)) cpSync(out + name, dest + name, { recursive: true });
}
// Page data is only read by the Next.js client router, which no published page uses.
rmSync(dest + "_next/data", { recursive: true, force: true });
// The landing page loads no script, yet Next.js still emits one for it. Its sample commands trip the secret scan.
const chunks = dest + "_next/static/chunks/pages/";
for (const name of readdirSync(chunks)) {
  if (name.startsWith("landing-")) rmSync(chunks + name);
}
console.log("published to gds/static");
