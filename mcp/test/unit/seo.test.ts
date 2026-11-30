// Search and AI-answer basics for both landing pages: a unique result-first title and a full description,
// JSON-LD that parses and matches the page, and a robots.txt and sitemap that list only the canonical pages.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readdirSync, readFileSync } from "node:fs";

const root = new URL("../../", import.meta.url);
const read = (path: string) => readFileSync(new URL(path, root), "utf8");
const ORIGIN = "https://mcp.nobrainer.tech";
const pages = {
  en: { html: read("public/index.html"), url: `${ORIGIN}/` },
  pl: { html: read("public/pl/index.html"), url: `${ORIGIN}/pl/` },
};

const title = (html: string) => html.match(/<title>([^<]*)<\/title>/)?.[1] ?? "";
const description = (html: string) => html.match(/<meta name="description" content="([^"]*)">/)?.[1] ?? "";

function graph(html: string): Record<string, any>[] {
  const blocks = [...html.matchAll(/<script type="application\/ld\+json">([\s\S]*?)<\/script>/g)];
  assert.equal(blocks.length, 1, "one JSON-LD block");
  return JSON.parse(blocks[0]![1]!)["@graph"];
}

for (const [lang, page] of Object.entries(pages)) {
  test(`${lang}: title states the result first and the brand last, 30 to 60 characters`, () => {
    const text = title(page.html);
    assert.ok(text.length >= 30 && text.length <= 60, `${text.length}: ${text}`);
    assert.ok(text.endsWith(" - NoBrainer Tech Flow MCP"), text);
  });

  test(`${lang}: description is 120 to 160 characters`, () => {
    const text = description(page.html);
    assert.ok(text.length >= 120 && text.length <= 160, `${text.length}: ${text}`);
  });

  test(`${lang}: JSON-LD describes this page and repeats its title and description`, () => {
    const nodes = graph(page.html);
    const byType = Object.fromEntries(nodes.map((n) => [n["@type"], n]));
    assert.deepEqual(Object.keys(byType).sort(), ["Organization", "SoftwareApplication", "WebPage"]);
    assert.equal(byType.WebPage.url, page.url);
    assert.equal(byType.WebPage.inLanguage, lang);
    assert.equal(byType.WebPage.name, title(page.html));
    assert.equal(byType.WebPage.description, description(page.html));
    assert.equal(byType.SoftwareApplication.offers.price, "0", "the page says the server is free");
  });
}

test("titles and descriptions differ between the languages", () => {
  assert.notEqual(title(pages.en.html), title(pages.pl.html));
  assert.notEqual(description(pages.en.html), description(pages.pl.html));
});

test("robots.txt allows crawling and points at the sitemap", () => {
  const robots = read("public/robots.txt");
  assert.match(robots, /^User-agent: \*\nAllow: \/$/m);
  assert.doesNotMatch(robots, /^Disallow: \/\s*$/m);
  assert.match(robots, new RegExp(`^Sitemap: ${ORIGIN}/sitemap.xml$`, "m"));
});

test("sitemap lists exactly the two canonical landing pages", () => {
  const locs = [...read("public/sitemap.xml").matchAll(/<loc>([^<]+)<\/loc>/g)].map((m) => m[1]);
  assert.deepEqual(locs, [pages.en.url, pages.pl.url]);
  for (const page of Object.values(pages)) {
    assert.ok(page.html.includes(`<link rel="canonical" href="${page.url}">`), page.url);
  }
});

test("an IndexNow key file at the site root holds its own name", () => {
  const keys = readdirSync(new URL("public/", root)).filter((name) => /^[0-9a-f]{32}\.txt$/.test(name));
  assert.equal(keys.length, 1, "one IndexNow key file");
  assert.equal(read(`public/${keys[0]}`), keys[0]!.slice(0, -4));
});
