// The Skills extension bundle: every advertised digest and size matches the served bytes.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { buildSkills, digestOf } from "../../scripts/build-skills.ts";
import { getSkill, listSkills, readSkillFile } from "../../src/skills.ts";

const bundle = JSON.parse(readFileSync(new URL("../../src/generated/skills.json", import.meta.url), "utf8"));

test("every advertised file has the digest and size of the bytes it serves", () => {
  const { skills } = listSkills();
  assert.ok(skills.length >= 19, "the portfolio and can-do are listed");
  for (const skill of skills) {
    assert.equal(skill.resources.filter((r) => r.uri === skill.uri).length, 1, `${skill.uri} lists SKILL.md once`);
    for (const r of skill.resources) {
      const bytes = Buffer.from(readSkillFile(r.uri)!.text, "utf8");
      assert.match(r.digest, /^sha256:[0-9a-f]{64}$/);
      assert.equal(r.digest, digestOf(bytes), `${r.uri} digest`);
      assert.equal(r.size, bytes.length, `${r.uri} size`);
    }
  }
});

test("a file changed without its digest is caught", () => {
  const file = bundle.skills[0].files[0];
  const changed = Buffer.from(`${file.text}\n`, "utf8");
  assert.notEqual(digestOf(changed), file.digest);
});

test("the active portfolio and can-do are served with their frontmatter", () => {
  const names = listSkills().skills.map((s) => s.frontmatter.name);
  assert.ok(names.includes("nobrainer-tech-flow") && names.includes("can-do"));
  for (const name of names) assert.ok(name === "can-do" || name.startsWith("nobrainer-"), name);
  assert.equal(getSkill("skill://nobrainer-tech-flow/SKILL.md")?.skill.frontmatter.name, "nobrainer-tech-flow");
  assert.equal(getSkill("skill://nobrainer-tech-flow/references/delivery.md"), undefined);
  assert.equal(readSkillFile("skill://nope/SKILL.md"), undefined);
});

test("the builder keeps exact bytes and rejects a skill without a matching name", () => {
  const files = new Map([
    ["skills/demo/SKILL.md", Buffer.from("---\nname: demo\ndescription: Use for demos.\n---\n# Demo\n")],
    ["skills/demo/references/a.md", Buffer.from("café\n")],
    ["README.md", Buffer.from("ignored")],
  ]);
  const built = buildSkills("v0", "abc", files);
  assert.deepEqual(built.skills.map((s) => [s.name, s.files.map((f) => [f.path, f.size])]), [["demo", [["references/a.md", 6], ["SKILL.md", files.get("skills/demo/SKILL.md")!.length]]]]);
  files.set("skills/other/SKILL.md", Buffer.from("---\nname: wrong\ndescription: x\n---\n"));
  assert.throws(() => buildSkills("v0", "abc", files), /frontmatter name is not "other"/);
});
