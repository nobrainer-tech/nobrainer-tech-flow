// The Flow skills of the pinned release, served through the MCP Skills extension
// (io.modelcontextprotocol/skills, beta): skills/list, skills/get, and resources/read
// of skill://<skill>/<file>. Bytes, digest and size come from src/generated/skills.json,
// built by scripts/build-skills.ts; the JSON sits at ../generated/ in both src/ and dist/.
import { readFileSync } from "node:fs";

export const SKILLS_EXTENSION = "io.modelcontextprotocol/skills";
const SCHEME = "skill://";
// Released bytes never change for a pinned tag; clients may cache for an hour.
const CACHE = { resultType: "complete" as const, ttlMs: 3_600_000, cacheScope: "public" as const };

type File = { path: string; text: string; digest: string; size: number };
type Entry = { name: string; description: string; files: File[] };
type Bundle = { tag: string; commit: string; skills: Entry[] };

function load(): Bundle {
  const data = JSON.parse(readFileSync(new URL("./generated/skills.json", import.meta.url), "utf8")) as Partial<Bundle>;
  if (typeof data.tag !== "string" || !Array.isArray(data.skills) || !data.skills.length) {
    throw new Error("generated/skills.json is malformed: run node scripts/build-skills.ts");
  }
  return data as Bundle;
}

const bundle = load();
const uriOf = (skill: string, path: string): string => `${SCHEME}${skill}/${path}`;
const files = new Map<string, File>();
for (const skill of bundle.skills) for (const file of skill.files) files.set(uriOf(skill.name, file.path), file);

export const SKILLS_TAG: string = bundle.tag;

function mimeOf(path: string): string {
  if (path.endsWith(".md")) return "text/markdown";
  if (path.endsWith(".json")) return "application/json";
  if (path.endsWith(".py")) return "text/x-python";
  return "text/plain";
}

function describe(skill: Entry) {
  return {
    uri: uriOf(skill.name, "SKILL.md"),
    frontmatter: { name: skill.name, description: skill.description },
    resources: skill.files.map((f) => ({ uri: uriOf(skill.name, f.path), digest: f.digest, size: f.size })),
  };
}

/** skills/list: every skill in one page (19 skills, far below any page limit). */
export function listSkills() {
  return { ...CACHE, skills: bundle.skills.map(describe) };
}

/** skills/get by the URI of a skill's SKILL.md; undefined for an unknown URI. */
export function getSkill(uri: unknown) {
  const skill = bundle.skills.find((s) => uriOf(s.name, "SKILL.md") === uri);
  return skill ? { ...CACHE, skill: describe(skill) } : undefined;
}

export function isSkillFile(uri: unknown): boolean {
  return typeof uri === "string" && files.has(uri);
}

export function isSkillManifest(uri: unknown): boolean {
  return typeof uri === "string" && uri.endsWith("/SKILL.md") && files.has(uri);
}

/** resources/read contents for one skill file; undefined for an unknown URI. */
export function readSkillFile(uri: string) {
  const file = files.get(uri);
  return file ? { uri, mimeType: mimeOf(file.path), text: file.text } : undefined;
}

/** resources/list entries for every skill file. */
export function skillResources() {
  return [...files].map(([uri, f]) => ({ uri, name: uri.slice(SCHEME.length), mimeType: mimeOf(f.path), size: f.size }));
}
