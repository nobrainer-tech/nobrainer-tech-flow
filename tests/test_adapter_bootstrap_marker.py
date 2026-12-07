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
const transform = (await plugin())['experimental.chat.messages.transform'];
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

    def test_pi_adds_the_bootstrap_when_the_user_only_names_the_marker(self) -> None:
        self.run_node(PI)


if __name__ == "__main__":
    unittest.main()
