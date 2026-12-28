// A wrong address answers 404 with our own page: public/404.html, which Vercel serves for every missing
// path except /api, and api/not-found.js, which sends the same page there.
import { test } from "node:test";
import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
// @ts-expect-error -- the functions in api/ are plain JavaScript without type declarations.
import { GET, HEAD } from "../../api/not-found.js";

const root = new URL("../../", import.meta.url);
const page = readFileSync(new URL("public/404.html", root), "utf8");
const config = JSON.parse(readFileSync(new URL("vercel.json", root), "utf8"));

test("the page stays out of search and shows how to connect and where Flow lives", () => {
  assert.match(page, /<meta name="robots" content="noindex,follow">/);
  assert.ok(page.includes("<code>https://mcp.nobrainer.tech/mcp</code>"));
  assert.match(page, /href="https:\/\/nobrainer\.tech\/flow\//);
  const landing = readFileSync(new URL("public/index.html", root), "utf8");
  assert.ok(page.includes('href="/#install"') && landing.includes('id="install"'));
});

test("the page works at any depth: every URL is absolute and every local file exists", () => {
  const urls = [...page.matchAll(/(?:href|src)="([^"]+)"|url\("([^"]+)"\)/g)].map((m) => (m[1] ?? m[2])!);
  assert.ok(urls.length > 5);
  for (const url of urls) {
    assert.match(url, /^(\/|https:\/\/)/, url);
    if (/^\/(fonts|media)\//.test(url)) assert.ok(existsSync(new URL(`public${url}`, root)), url);
  }
});

test("a wrong /api address gets the same page with status 404", async () => {
  const res = GET(new Request("https://mcp.nobrainer.tech/api/nope"));
  assert.equal(res.status, 404);
  assert.match(res.headers.get("content-type") ?? "", /^text\/html/);
  assert.equal(await res.text(), page);
  const head = HEAD(new Request("https://mcp.nobrainer.tech/api/nope", { method: "HEAD" }));
  assert.equal(head.status, 404);
  assert.equal(await head.text(), "");
});

test("the /api catch-all comes after the real routes, and the function ships the page", () => {
  const sources = config.rewrites.map((r: { source: string }) => r.source);
  assert.deepEqual(sources, ["/mcp", "/.well-known/openai-apps-challenge", "/api(.*)"]);
  assert.equal(config.functions["api/not-found.js"].includeFiles, "public/404.html");
});
