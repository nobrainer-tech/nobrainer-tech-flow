"""OpenCode and Pi add the bootstrap once, and only their own block suppresses it.

A user message that mentions or quotes NOBRAINER_BOOTSTRAP_V1 is not the bootstrap
(issue #227): the adapters must still add it, keep the user's text and never add it
twice on a repeated transform or after a compaction.
"""

from __future__ import annotations

import subprocess
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]

PROMPTS = r"""
const BOOTSTRAP = (await import('node:fs')).readFileSync('adapters/bootstrap.md', 'utf8').trimEnd();
const prompts = ['hello', 'What does NOBRAINER_BOOTSTRAP_V1 mean?',
  'Why does my log say <!-- NOBRAINER_BOOTSTRAP_V1 --> here?',
  '> <!-- NOBRAINER_BOOTSTRAP_V1 -->\n> quoted from an earlier answer'];
const blocks = (text) => text.split(BOOTSTRAP).length - 1;
"""

OPENCODE = PROMPTS + r"""
import plugin from './.opencode/plugins/nobrainer-tech-skills.js';
// OpenCode 1.x reads the default export's server(); the named 1.x export stays the same function.
import { NoBrainerTechSkillsPlugin } from './.opencode/plugins/nobrainer-tech-skills.js';
if (plugin.server !== NoBrainerTechSkillsPlugin) process.exit(9);
const transform = (await plugin.server())['experimental.chat.messages.transform'];
for (const [n, prompt] of prompts.entries()) {
  const output = {messages: [{info: {id: 'm', role: 'user'}, parts: [{id: 'p', type: 'text', text: prompt}]}]};
  await transform({}, output);
  await transform({}, output);  // a repeated transform of the same request
  const parts = output.messages[0].parts;
  if (parts.length !== 1) process.exit(10 + n);
  if (parts[0].text !== `${BOOTSTRAP}\n\n${prompt}`) process.exit(20 + n);
}
// After a compaction the first user message has no text part; the synthetic part is
// recognised on the next transform, and a later message naming the marker stays as written.
const output = {messages: [{info: {id: 'm', role: 'user'}, parts: [{id: 'c', type: 'compaction'}]},
  {info: {id: 'n', role: 'user'}, parts: [{type: 'text', text: 'NOBRAINER_BOOTSTRAP_V1?'}]}]};
await transform({}, output);
await transform({}, output);
const all = output.messages.flatMap(m => m.parts.map(p => p.text || '')).join('\n');
if (blocks(all) !== 1 || output.messages[0].parts.length !== 2) process.exit(30);
if (output.messages[1].parts[0].text !== 'NOBRAINER_BOOTSTRAP_V1?') process.exit(31);
"""

# OpenCode 2.x refuses a default export without an id and setup() ("Plugin must export a
# default definition with an id and an effect or setup function"), so Flow loaded nothing.
OPENCODE_V2 = PROMPTS + r"""
import plugin from './.opencode/plugins/nobrainer-tech-skills.js';
import { readdirSync, existsSync } from 'node:fs';
if (typeof plugin !== 'object' || typeof plugin.id !== 'string' || !plugin.id.trim()) process.exit(1);
if (typeof plugin.setup !== 'function' || typeof plugin.server !== 'function') process.exit(2);
const userSkill = {id: 'can-do', name: 'can-do', description: 'user copy', path: '/u', content: 'u'};
const registry = new Map([['can-do', userSkill]]);
let transformSkills, context;
await plugin.setup({
  skill: {transform: async (callback) => { transformSkills = callback; }},
  session: {hook: async (name, callback) => { if (name === 'context') context = callback; }},
});
transformSkills({get: (id) => registry.get(id), add: (skill) => registry.set(skill.id, skill)});
const expected = readdirSync('skills').filter((name) => existsSync(`skills/${name}/SKILL.md`));
for (const name of expected) {
  const skill = registry.get(name);
  if (!skill || !skill.description || !skill.content) process.exit(3);
  if (skill.content.startsWith('---') || skill.name !== name) process.exit(4);
}
if (registry.get('can-do') !== userSkill) process.exit(5);  // the user's own copy wins
if (typeof context !== 'function') process.exit(6);
for (const [n, prompt] of prompts.entries()) {
  const event = {messages: [{id: 'm', role: 'user', content: [{type: 'text', text: prompt}]}]};
  context(event);
  context(event);  // a second hook on the same request adds nothing
  const parts = event.messages[0].content;
  if (parts.length !== 1 || parts[0].text !== `${BOOTSTRAP}\n\n${prompt}`) process.exit(10 + n);
}
// After a compaction the first user message has no text; a later marker question stays as written.
const event = {messages: [{id: 'c', role: 'user', content: [{type: 'file', uri: 'file:///a'}]},
  {id: 'n', role: 'user', content: [{type: 'text', text: 'NOBRAINER_BOOTSTRAP_V1?'}]}]};
context(event);
context(event);
const all = event.messages.flatMap((m) => m.content.map((p) => p.text || '')).join('\n');
if (blocks(all) !== 1 || event.messages[0].content[0].text !== BOOTSTRAP) process.exit(30);
if (event.messages[1].content[0].text !== 'NOBRAINER_BOOTSTRAP_V1?') process.exit(31);
context({messages: null});  // a malformed request never throws into the host
"""

PI = PROMPTS + r"""
import plugin from './.pi/extensions/nobrainer-tech-skills.js';
const handlers = new Map();
plugin({on: (name, handler) => handlers.set(name, handler)});
const context = handlers.get('context');
const textOf = (messages) => messages.flatMap(m => Array.isArray(m.content)
  ? m.content.map(p => p.text || '') : [m.content || '']).join('\n');
for (const [n, prompt] of prompts.entries()) {
  for (const content of [prompt, [{type: 'text', text: prompt}]]) {
    const result = await context({messages: [{role: 'user', content}]});
    if (result === undefined) process.exit(10 + n);
    const text = textOf(result.messages);
    if (blocks(text) !== 1 || !text.endsWith(prompt)) process.exit(20 + n);
    if (await context({messages: result.messages}) !== undefined) process.exit(30 + n);
  }
}
// A compaction summary that quotes the marker, or even the whole block, is not the
// added bootstrap: the next request still gets exactly one.
for (const summary of ['Earlier: NOBRAINER_BOOTSTRAP_V1 was discussed.', BOOTSTRAP]) {
  const result = await context({messages: [{role: 'compactionSummary', content: summary},
    {role: 'user', content: 'next'}]});
  if (result === undefined || result.messages[0].role !== 'compactionSummary') process.exit(40);
  if (!textOf([result.messages[1]]).startsWith(BOOTSTRAP)) process.exit(41);
  if (await context({messages: result.messages}) !== undefined) process.exit(42);
}
"""


class BootstrapMarkerTests(unittest.TestCase):
    def run_node(self, script: str) -> None:
        result = subprocess.run(
            ["node", "--input-type=module", "-e", script],
            cwd=ROOT,
            text=True,
            capture_output=True,
            check=False,
        )
        self.assertEqual(0, result.returncode, result.stdout + result.stderr)

    def test_opencode_adds_the_bootstrap_when_the_user_only_names_the_marker(self) -> None:
        self.run_node(OPENCODE)

    def test_opencode_2_loads_the_default_export_and_adds_skills_and_the_bootstrap(self) -> None:
        self.run_node(OPENCODE_V2)

    def test_pi_adds_the_bootstrap_when_the_user_only_names_the_marker(self) -> None:
        self.run_node(PI)


if __name__ == "__main__":
    unittest.main()
