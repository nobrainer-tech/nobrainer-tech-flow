from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from tests.support import find_bash


ROOT = Path(__file__).resolve().parents[1]
BOOTSTRAP_MARKER = "NOBRAINER_BOOTSTRAP_V1"

CANONICAL_SKILLS = {
    "nobrainer-context",
    "nobrainer-skill-doctor",
    "nobrainer-autoimprove",
    "nobrainer-auto-fine-tune",
    "nobrainer-browser",
    "nobrainer-build",
    "nobrainer-decide",
    "nobrainer-dispatcher",
    "nobrainer-research",
    "nobrainer-writing",
    "nobrainer-rca",
    "nobrainer-review",
    "nobrainer-security",
    "nobrainer-sessions",
    "nobrainer-spec-driven-development",
    "nobrainer-team",
    "nobrainer-tech-flow",
    "nobrainer-wiki",
}


class AdapterTests(unittest.TestCase):
    def test_shared_bootstrap_is_small_scoped_and_portable(self) -> None:
        path = ROOT / "adapters" / "bootstrap.md"
        text = path.read_text(encoding="utf-8")
        normalized = " ".join(text.split())
        self.assertIn(BOOTSTRAP_MARKER, text)
        self.assertIn("nobrainer-tech-flow", text)
        self.assertIn("correction", text.lower())
        self.assertIn("simple", text.lower())
        self.assertIn("owner gate", text.lower())
        for contract in (
            "literal failure, local evidence and smallest reproducer",
            "Query useful wiki decisions",
            "Use current internet research when the remedy depends",
            "RESEARCH_BLOCKED",
            "choose no remedy dependent",
            "Work in one MAIN loop",
            "delegate only for parallel work, context isolation, independent review or specialization",
            "MAIN integrates and verifies",
            "short Progress checklist",
            "detailed ledger only",
            "supersedes the old requirement",
            "invalidates affected TODO and evidence",
            "Failed review returns to Build",
            "invalidates stale proof",
            "No mode authorizes global instructions",
        ):
            self.assertIn(contract, normalized)
        self.assertLessEqual(len(text.split()), 220)
        self.assertNotIn("/" + "Users" + "/", text)
        self.assertNotIn("continue until done", text.lower())

    def test_all_problem_gate_entrypoints_calibrate_local_and_web_evidence(self) -> None:
        paths = (
            ROOT / "adapters" / "bootstrap.md",
            ROOT / "skills" / "nobrainer-tech-flow" / "references" / "setup.md",
            ROOT / ".github" / "copilot-instructions.md",
        )
        for path in paths:
            with self.subTest(path=path.relative_to(ROOT)):
                normalized = " ".join(path.read_text(encoding="utf-8").split())
                self.assertIn("RESEARCH_BLOCKED", normalized)
                self.assertIn("choose no remedy", normalized)
                self.assertIn("internet research", normalized)
                self.assertIn("local", normalized.lower())

    def test_session_start_hook_emits_one_platform_specific_context(self) -> None:
        hook = ROOT / "hooks" / "session-start"
        claude_hook_path = ROOT / "hooks" / "claude-hooks.json"
        claude_hooks = json.loads(claude_hook_path.read_text())
        cursor_hooks = json.loads(
            (ROOT / "hooks" / "hooks-cursor.json").read_text()
        )
        claude_manifest = json.loads(
            (ROOT / ".claude-plugin" / "plugin.json").read_text()
        )
        self.assertEqual("./hooks/claude-hooks.json", claude_manifest["hooks"])
        self.assertFalse((ROOT / "hooks" / "hooks.json").exists())
        # Every plugin user loads this file, so the opt-in guards must never land in it.
        self.assertEqual({"SessionStart"}, set(claude_hooks["hooks"]))
        self.assertNotIn("flow_guard", claude_hook_path.read_text())
        claude_entry = claude_hooks["hooks"]["SessionStart"][0]
        cursor_entry = cursor_hooks["hooks"]["sessionStart"][0]
        self.assertEqual("startup|resume|clear|compact|fork", claude_entry["matcher"])
        self.assertIn("${CLAUDE_PLUGIN_ROOT}", claude_entry["hooks"][0]["command"])
        self.assertEqual(
            '"${CURSOR_PLUGIN_ROOT}/hooks/run-hook.cmd" session-start',
            cursor_entry["command"],
        )
        cases = (
            ({"CLAUDE_PLUGIN_ROOT": str(ROOT)}, "hookSpecificOutput"),
            (
                {
                    "CLAUDE_PLUGIN_ROOT": str(ROOT),
                    "CURSOR_PLUGIN_ROOT": str(ROOT),
                },
                "additional_context",
            ),
        )
        bash = find_bash()
        if bash is None:
            self.skipTest("bash is not available")
        for extra_env, expected_key in cases:
            with self.subTest(expected_key=expected_key):
                # Inherit the environment and drop only the host variables, so the case
                # names exactly one host.
                environment = {
                    key: value
                    for key, value in os.environ.items()
                    if key not in ("CLAUDE_PLUGIN_ROOT", "CURSOR_PLUGIN_ROOT")
                }
                environment.update(extra_env)
                result = subprocess.run(
                    [bash, str(hook)],
                    cwd=ROOT,
                    env=environment,
                    text=True,
                    capture_output=True,
                    check=False,
                )
                self.assertEqual(0, result.returncode, result.stderr)
                payload = json.loads(result.stdout)
                if expected_key == "hookSpecificOutput":
                    self.assertEqual({"hookSpecificOutput"}, set(payload))
                    context = payload[expected_key]["additionalContext"]
                    self.assertEqual(
                        "SessionStart", payload[expected_key]["hookEventName"]
                    )
                else:
                    self.assertEqual({expected_key}, set(payload))
                    context = payload[expected_key]
                self.assertIn(BOOTSTRAP_MARKER, context)
                self.assertIn("nobrainer-tech-flow", context)
                self.assertLess(len(context), 2_000)

    def test_opencode_registers_skills_and_injects_bootstrap_once(self) -> None:
        script = r"""
import path from 'node:path';
import plugin from './.opencode/plugins/nobrainer-tech-skills.js';
const instance = await plugin.server();
const config = {};
await instance.config(config);
await instance.config(config);
if (config.skills.paths.length !== 1 || path.basename(config.skills.paths[0]) !== 'skills') process.exit(2);
const output = {messages: [{info: {role: 'user'}, parts: [{id: 'part-1', type: 'text', text: 'hello'}]}]};
await instance['experimental.chat.messages.transform']({}, output);
await instance['experimental.chat.messages.transform']({}, output);
const parts = output.messages[0].parts;
const combined = parts.map(part => part.text || '').join('\n');
const count = combined.split('NOBRAINER_BOOTSTRAP_V1').length - 1;
if (parts.length !== 1 || parts[0].id !== 'part-1') process.exit(3);
if (count !== 1 || !combined.includes('nobrainer-tech-flow') || !combined.endsWith('\n\nhello')) process.exit(4);
"""
        result = subprocess.run(
            ["node", "--input-type=module", "-e", script],
            cwd=ROOT,
            text=True,
            capture_output=True,
            check=False,
        )
        self.assertEqual(0, result.returncode, result.stdout + result.stderr)

    def test_portable_gemini_and_kimi_manifests_bind_the_canonical_source(self) -> None:
        canonical_version = json.loads(
            (ROOT / "package.json").read_text(encoding="utf-8")
        )["version"]
        portable = json.loads((ROOT / "plugin.json").read_text())
        gemini = json.loads((ROOT / "gemini-extension.json").read_text())
        kimi = json.loads((ROOT / ".kimi-plugin" / "plugin.json").read_text())
        for manifest in (portable, gemini, kimi):
            self.assertEqual("nobrainer-tech-flow", manifest["name"])
            self.assertEqual(canonical_version, manifest["version"])
        self.assertEqual(
            "https://agent-plugins.org/schemas/1.0.0/plugin.schema.json",
            portable["$schema"],
        )
        self.assertEqual("GEMINI.md", gemini["contextFileName"])
        self.assertEqual("./skills/", kimi["skills"])
        self.assertEqual("nobrainer-tech-flow", kimi["sessionStart"]["skill"])
        self.assertIn("visible sessions", kimi["skillInstructions"])
        self.assertNotIn("repository", kimi)
        self.assertNotIn("capabilities", kimi["interface"])
        # The manifests bind ./skills/, which also holds the pinned can-do companion.
        self.assertEqual(
            CANONICAL_SKILLS | {"can-do"},
            {path.parent.name for path in (ROOT / "skills").glob("*/SKILL.md")},
        )
        self.assertFalse((ROOT / ".devin-plugin" / "plugin.json").exists())
        self.assertFalse((ROOT / ".hermes-plugin" / "plugin.yaml").exists())
        self.assertEqual(
            "@./adapters/bootstrap.md\n",
            (ROOT / "GEMINI.md").read_text(encoding="utf-8"),
        )

    def test_pi_extension_leaves_skills_to_the_manifest_and_reinjects_per_prompt(self) -> None:
        pi = json.loads((ROOT / "package.json").read_text(encoding="utf-8"))["pi"]
        self.assertEqual(["./skills"], pi["skills"])
        script = r"""
import plugin from './.pi/extensions/nobrainer-tech-skills.js';
const handlers = new Map();
plugin({on: (name, handler) => handlers.set(name, handler)});
if ([...handlers.keys()].join() !== 'context') process.exit(2);
const textOf = (messages) => messages.flatMap(m => Array.isArray(m.content) ? m.content.map(p => p.text || '') : [m.content || '']).join('\n');
let result = await handlers.get('context')({messages: [{role: 'user', content: 'hello'}]});
let text = textOf(result.messages);
if (!text.includes('NOBRAINER_BOOTSTRAP_V1')) process.exit(4);
const second = await handlers.get('context')({messages: result.messages});
if (second !== undefined) process.exit(5);
if (text.split('NOBRAINER_BOOTSTRAP_V1').length - 1 !== 1) process.exit(6);
result = await handlers.get('context')({messages: [{role: 'user', content: 'next prompt'}]});
text = textOf(result.messages);
if (!text.includes('NOBRAINER_BOOTSTRAP_V1')) process.exit(7);
if (text.split('NOBRAINER_BOOTSTRAP_V1').length - 1 !== 1) process.exit(8);
result = await handlers.get('context')({messages: [{role: 'compactionSummary', content: 'summary'}, {role: 'user', content: 'next'}]});
text = textOf(result.messages);
if (result.messages[0].role !== 'compactionSummary' || !textOf([result.messages[1]]).includes('NOBRAINER_BOOTSTRAP_V1')) process.exit(9);
if (text.split('NOBRAINER_BOOTSTRAP_V1').length - 1 !== 1) process.exit(10);
// The host rebuilds the list for each request: the added message must be the same one until a
// compaction starts a new window, or an extension that reads its timestamp breaks the cache match.
const added = async (messages) => JSON.stringify((await handlers.get('context')({messages})).messages.find(m => textOf([m]).includes('NOBRAINER_BOOTSTRAP_V1')));
const first = {role: 'user', content: 'hello', timestamp: 101}, later = {role: 'user', content: 'more', timestamp: 102};
if (await added([first]) !== await added([first, later])) process.exit(11);
if (JSON.parse(await added([first])).timestamp !== 101) process.exit(12);
const summary = {role: 'compactionSummary', content: 'summary', timestamp: 200};
if (JSON.parse(await added([summary, later])).timestamp !== 102) process.exit(13);
if (JSON.parse(await added([summary])).timestamp !== 200) process.exit(14);
"""
        result = subprocess.run(
            ["node", "--input-type=module", "-e", script],
            cwd=ROOT,
            text=True,
            capture_output=True,
            check=False,
        )
        self.assertEqual(0, result.returncode, result.stdout + result.stderr)

    def test_opencode_adds_a_text_part_when_the_first_message_has_none(self) -> None:
        script = r"""
import plugin from './.opencode/plugins/nobrainer-tech-skills.js';
const transform = (await plugin.server())['experimental.chat.messages.transform'];
const output = {messages: [{info: {id: 'msg-1', sessionID: 'ses-1', role: 'user'}, parts: [{id: 'part-1', type: 'compaction'}]}]};
await transform({}, output);
await transform({}, output);
const parts = output.messages[0].parts;
if (parts.length !== 2) process.exit(2);
const [added, original] = parts;
if (added.type !== 'text' || added.synthetic !== true) process.exit(3);
if (added.messageID !== 'msg-1' || added.sessionID !== 'ses-1') process.exit(4);
if (!added.text.includes('NOBRAINER_BOOTSTRAP_V1') || original.id !== 'part-1') process.exit(5);
"""
        result = subprocess.run(
            ["node", "--input-type=module", "-e", script],
            cwd=ROOT,
            text=True,
            capture_output=True,
            check=False,
        )
        self.assertEqual(0, result.returncode, result.stdout + result.stderr)

    def test_js_adapters_survive_a_missing_bootstrap_file(self) -> None:
        opencode = r"""
const { default: plugin } = await import(process.env.ADAPTER_URL);
const output = {messages: [{info: {role: 'user'}, parts: [{type: 'text', text: 'hello'}]}]};
await (await plugin.server())['experimental.chat.messages.transform']({}, output);
if (output.messages[0].parts[0].text !== 'hello') process.exit(2);
let context;
await plugin.setup({skill: {transform: async () => {}},
  session: {hook: async (name, callback) => { context = callback; }}});
const request = {messages: [{role: 'user', content: [{type: 'text', text: 'hello'}]}]};
context(request);
if (request.messages[0].content[0].text !== 'hello') process.exit(3);
"""
        pi = r"""
const { default: plugin } = await import(process.env.ADAPTER_URL);
const handlers = new Map();
plugin({on: (name, handler) => handlers.set(name, handler)});
const result = await handlers.get('context')({messages: [{role: 'user', content: 'hello'}]});
if (result !== undefined) process.exit(2);
"""
        cases = (
            (".opencode/plugins/nobrainer-tech-skills.js", opencode),
            (".pi/extensions/nobrainer-tech-skills.js", pi),
        )
        for relative, script in cases:
            with self.subTest(adapter=relative), tempfile.TemporaryDirectory() as directory:
                # A lone adapter file has no adapters/bootstrap.md two levels up.
                copy = Path(directory) / relative
                copy = copy.with_suffix(".mjs")
                copy.parent.mkdir(parents=True)
                shutil.copy2(ROOT / relative, copy)
                result = subprocess.run(
                    ["node", "--input-type=module", "-e", script],
                    env={**os.environ, "ADAPTER_URL": copy.as_uri()},
                    text=True,
                    capture_output=True,
                    check=False,
                )
                self.assertEqual(0, result.returncode, result.stdout + result.stderr)

    def test_hook_scripts_keep_lf_line_endings_on_every_platform(self) -> None:
        # A Windows checkout with core.autocrlf=true turns unpinned text files into CRLF:
        # bash cannot run the hook scripts then, and the bootstrap would reach the model
        # with carriage returns.
        attributes = (ROOT / ".gitattributes").read_text(encoding="utf-8").splitlines()
        for name in ("hooks/session-start", "hooks/run-hook.cmd", "adapters/bootstrap.md"):
            with self.subTest(file=name):
                self.assertIn(f"{name} text eol=lf", attributes)
                self.assertNotIn(b"\r", (ROOT / name).read_bytes())

    def test_codex_marketplace_entry_matches_the_plugin_manifest(self) -> None:
        marketplace = json.loads(
            (ROOT / ".agents" / "plugins" / "marketplace.json").read_text(encoding="utf-8")
        )
        manifest = json.loads(
            (ROOT / ".codex-plugin" / "plugin.json").read_text(encoding="utf-8")
        )
        # docs/INSTALL.md and docs/COMPATIBILITY.md give the `plugin@marketplace` form.
        self.assertEqual("nobrainer-tech", marketplace["name"])
        (entry,) = marketplace["plugins"]
        self.assertEqual(manifest["name"], entry["name"])
        self.assertEqual({"source": "local", "path": "./"}, entry["source"])
        prompts = manifest["interface"]["defaultPrompt"]
        self.assertLessEqual(len(prompts), 3)
        for prompt in prompts:
            with self.subTest(prompt=prompt):
                self.assertLessEqual(len(prompt), 128)


if __name__ == "__main__":
    unittest.main()
