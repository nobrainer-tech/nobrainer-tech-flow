// Builds src/generated/skills.json: every file of every skill at the pinned Flow
// release (content/SOURCE.json tag and commit), for the MCP Skills extension
// (io.modelcontextprotocol/skills). Each file keeps its exact bytes with a
// sha256:{hex} digest and byte size, as the extension requires.
// Usage: node scripts/build-skills.ts [--repo <checkout>] [--check]
import { execFileSync } from 'node:child_process';
import { createHash } from 'node:crypto';
import { readFileSync, writeFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { splitFrontmatter } from './build-content.ts';

export type SkillFile = { path: string; text: string; digest: string; size: number };
export type SkillEntry = { name: string; description: string; files: SkillFile[] };
export type SkillsBundle = { tag: string; commit: string; skills: SkillEntry[] };

// The extension's per-skill limits.
export const MAX_FILES = 512;
export const MAX_BYTES = 16 * 1024 * 1024;

export const digestOf = (bytes: Buffer): string => `sha256:${createHash('sha256').update(bytes).digest('hex')}`;

/** Pure core: group the release's skill files into the bundle; throws on any problem. */
export function buildSkills(tag: string, commit: string, files: Map<string, Buffer>): SkillsBundle {
  const errors: string[] = [];
  const bySkill = new Map<string, SkillFile[]>();
  for (const [full, bytes] of [...files].sort(([a], [b]) => a.localeCompare(b))) {
    const match = /^skills\/([a-z0-9-]+)\/(.+)$/.exec(full);
    if (!match) continue;
    const [, name = '', path = ''] = match;
    const text = bytes.toString('utf8');
    if (!Buffer.from(text, 'utf8').equals(bytes)) {
      errors.push(`${full}: not valid UTF-8; the bundle serves text only`);
      continue;
    }
    const list = bySkill.get(name) ?? [];
    list.push({ path, text, digest: digestOf(bytes), size: bytes.length });
    bySkill.set(name, list);
  }
  const skills: SkillEntry[] = [];
  for (const [name, list] of [...bySkill].sort(([a], [b]) => a.localeCompare(b))) {
    const main = list.find((f) => f.path === 'SKILL.md');
    if (!main) continue; // not a skill directory
    const meta = splitFrontmatter(main.text).meta;
    const description = typeof meta.description === 'string' ? meta.description : '';
    if (meta.name !== name) errors.push(`skills/${name}/SKILL.md: frontmatter name is not "${name}"`);
    if (!description) errors.push(`skills/${name}/SKILL.md: no frontmatter description`);
    if (list.length > MAX_FILES) errors.push(`skills/${name}: ${list.length} files exceeds ${MAX_FILES}`);
    const total = list.reduce((sum, f) => sum + f.size, 0);
    if (total > MAX_BYTES) errors.push(`skills/${name}: ${total} bytes exceeds ${MAX_BYTES}`);
    skills.push({ name, description, files: list });
  }
  if (!skills.length) errors.push(`no skills found at ${tag}`);
  if (errors.length) throw new Error(errors.join('\n'));
  return { tag, commit, skills };
}

const ROOT = new URL('../', import.meta.url);
const SOURCE_PATH = new URL('content/SOURCE.json', ROOT);
const OUTPUT_PATH = new URL('src/generated/skills.json', ROOT);

function readRelease(repo: string, commit: string): Map<string, Buffer> {
  const git = (...args: string[]): Buffer => execFileSync('git', ['-C', repo, ...args], { maxBuffer: 64 << 20, stdio: ['ignore', 'pipe', 'pipe'] });
  const paths = git('ls-tree', '-r', '--name-only', commit, '--', 'skills').toString('utf8').split('\n').filter(Boolean);
  return new Map(paths.map((path) => [path, git('show', `${commit}:${path}`)]));
}

function main(args: string[]): void {
  const at = args.indexOf('--repo');
  const repo = at >= 0 ? (args[at + 1] ?? '') : fileURLToPath(new URL('../', ROOT));
  const source = JSON.parse(readFileSync(SOURCE_PATH, 'utf8')) as { tag: string; commit: string };
  const json = `${JSON.stringify(buildSkills(source.tag, source.commit, readRelease(repo, source.commit)), null, 1)}\n`;
  if (args.includes('--check')) {
    if (readFileSync(OUTPUT_PATH, 'utf8') !== json) throw new Error('src/generated/skills.json is stale: run npm run build:skills');
    console.log(`OK: skills.json matches ${source.tag}`);
    return;
  }
  writeFileSync(OUTPUT_PATH, json);
  console.log(`wrote src/generated/skills.json from ${source.tag}`);
}

if (process.argv[1] && fileURLToPath(import.meta.url) === process.argv[1]) {
  try {
    main(process.argv.slice(2));
  } catch (error) {
    console.error((error as Error).message);
    process.exit(1);
  }
}
