"""What the Claude-directory edition leaves out and the exact text it changes.

directory_edition.py applies these tables and explains why the edition exists. The directory
refused v2.16.0 because about 518 KB of text in 76 files is more than it reviews in full, so
the edition carries the ten core modules and the references they need. Text that pointed to a
left-out file is rewritten here to say what to do instead.
"""

from __future__ import annotations

from directory_texts import PRIVACY_NEW, PRIVACY_OLD

# Whole modules the edition leaves out. The browser module was refused for what it does; the
# others serve long-running setups (queues, visible sessions, tuning, a wiki), not one task.
OMIT_MODULES = ("auto-fine-tune", "autoimprove", "browser", "context", "dispatcher", "sessions",
                "skill-doctor", "wiki")
OMIT_PREFIXES = tuple(f"skills/nobrainer-{name}/" for name in OMIT_MODULES)
MODULES = 18 - len(OMIT_MODULES)

_FLOW = "skills/nobrainer-tech-flow/references/"
# References that describe Flow's own scripts, installer, settings and unattended runs, none of
# which this edition has, or that only record background research.
OMIT_FILES = frozenset([
    *(f"{_FLOW}{name}.md" for name in (
        "background-wait", "closing-the-loop", "codex-routing", "daily-update", "init", "issue-autopilot",
        "issue-labels", "optional-decisions", "packs", "project-start", "prompt-cache", "routines",
        "routing", "setup", "tools", "worktrees")),
    "skills/nobrainer-review/references/fallback-review.md",
    "skills/nobrainer-writing/references/research.md",
])

ASK = "after the user's yes for that pull request"

REWRITES: dict[str, list[tuple[str, str]]] = {
    "skills/nobrainer-tech-flow/SKILL.md": [
        ("- [routing](references/routing.md): choosing a specialist beyond the list below;\n"
         "  [model routing](references/model-routing.md) when selecting a model or effort;\n"
         "- [setup](references/setup.md) to set up, upgrade or repair Flow;\n",
         "- [model routing](references/model-routing.md) when selecting a model or effort;\n"),
        ("- [config](references/config.md), [tools](references/tools.md), [role packs](references/packs.md) and "
         "[init](references/init.md) for settings, consents, scripts, guards; with no `.nobrainer/flow.json`, run init once first;\n",
         "- [config](references/config.md) before a merge, or to choose where task state lives;\n"),
        ("Repository work stays in the opened checkout unless the [worktree rule](references/worktrees.md) names a reason for a separate one.\n",
         "Repository work stays in the opened checkout unless the user asks for a separate one or another\n"
         "writer is working in it.\n"),
        ("## Session care and updates\n\n"
         "For resumable, long or delegated work with `nobrainer-sessions` installed, run Sessions "
         "[startup and health](../nobrainer-sessions/references/session-restart.md#automatic-start-and-observation).\n"
         "Restart or archive needs separate consent from the user and verified takeover.\n"
         "At first use per local calendar day, run the [daily update](references/daily-update.md)\n"
         "check and tell the user when an update exists; upgrade only within standing authorization.\n",
         "## Updates and the full product\n\n"
         "Updates come only through the client's plugin manager; this edition never downloads or installs\n"
         "a new version itself. Restarting or archiving a conversation needs the user's separate consent.\n\n"
         "This edition holds ten core modules. Queues, visible sessions, browser checks, wiki\n"
         "upkeep and tuning belong to the full product: when a task needs one, use the host's own tools and\n"
         "say what stays undone or unchecked.\n"),
        ("- `nobrainer-browser` for rendered behavior or trace evidence;\n",
         "- rendered behavior: this edition has no browser module, so check it with the project's own\n"
         "  tests and report what stays unchecked;\n"),
        ("- `nobrainer-team` for capability gaps; native subagents for bounded independent work;\n"
         "  `nobrainer-dispatcher` for a real queue and `nobrainer-sessions` for durable visible sessions;\n"
         "- `nobrainer-auto-fine-tune` at first setup for capability discovery.\n",
         "- `nobrainer-team` for capability gaps; native subagents for bounded independent work.\n"),
        ("Autonomy does not expand authority. A PR whose DoD is met on its head merges\n"
         "without asking ([merging](references/config.md#merging)). Deploy, publish, spend,\n",
         "Autonomy does not expand authority. A PR whose DoD is met on its head merges\n"
         f"{ASK} ([merging](references/config.md#merging)). Deploy, publish, spend,\n"),
        ("Persist only durable, sourced, authorized and non-secret knowledge. Use\n"
         "`nobrainer-autoimprove` only with a frozen baseline, calibrated evaluator outside\n"
         "candidate write scope and a fresh holdout. For maintenance after delivery, use\n"
         "[closing the loop](references/closing-the-loop.md).\n",
         "Persist only durable, sourced, authorized and non-secret knowledge.\n"),
    ],
    f"{_FLOW}autopilot.md": [
        ("- **Ready work exists:** continue the loop without asking for routine \"continue\"\n"
         "  permission. Batch",
         "- **Ready work exists:** continue the loop with the next ready unit; consequential\n"
         "  actions keep their own gates. Batch"),
        ("When the work source is the issue\n"
         "queue, also follow [issue autopilot](issue-autopilot.md); standing PR and issue review\n"
         "runs as [routines](routines.md).\n",
         "When the work source is the issue\n"
         "queue, take one issue at a time and leave each finished PR for the user's yes.\n"),
    ],
    f"{_FLOW}communication.md": [
        ("Durable or authorized visible work keeps\n"
         "the full Sessions/Dispatcher contract, including exact identity, lease, transport\n"
         "and recovery. The compact", "The compact"),
    ],
    f"{_FLOW}correction-hooks.md": [
        ("routing and use `nobrainer-sessions` to request and read back a controlled\n",
         "routing and use the host's own worker controls to request and read back a controlled\n"),
        ("`nobrainer-wiki` mode `ADD` when the decision", "its own maintenance rules when the decision"),
        ("4. Route repeatable skill or prompt behavior to `nobrainer-autoimprove` with the\n"
         "   failing scenario as development evidence and a separate holdout.",
         "4. For repeatable skill or prompt behavior, propose the edit to the user with the\n"
         "   failing scenario as evidence and a second scenario that the edit was not tuned on."),
        ("Use `nobrainer-autoimprove` only when the defect belongs to a skill, prompt or\n"
         "workflow control rather than product code.",
         "When the defect belongs to a skill, prompt or workflow control rather than product\n"
         "code, propose the edit to the user."),
        ("-> `nobrainer-wiki`;", "-> the project's existing wiki or docs;"),
        ("-> `nobrainer-autoimprove`.", "-> a proposed edit for the user to review."),
    ],
    f"{_FLOW}delivery.md": [
        ("The worker invocation contract is in\n"
         "[session transport](../../nobrainer-sessions/references/transport.md#short-lived-cli-workers).\n",
         "Give the worker its scope, limits and expected\noutput in one brief, and read its result back before you use it.\n"),
        ("needs no Dispatcher queue; MAIN", "needs no queue; MAIN"),
        ("Durable queues retain the [long-run state](long-run-state.md) and full\nSessions/Dispatcher contract.",
         "Durable queues keep the [long-run state](long-run-state.md)."),
        ("written to the tracker; the\nskeleton comes from `flow_evidence.py report`):", "written to the tracker):"),
        (" How: [wait without a model](background-wait.md).", ""),
        ("is a launch setting (`flow_launch.py`, [config](config.md#context-window));\n", "is a launch setting of the client;\n"),
        ("becomes a script or a hook ([tools](tools.md)); the model\n", "becomes a script or a hook; the model\n"),
    ],
    f"{_FLOW}full-lifecycle.md": [
        ("At first project use, follow [project start](project-start.md)\n"
         "for the existing tree/layers, goal direction and wiki boundary.",
         "At first project use, read\nthe existing tree/layers, the goal direction and where durable notes live."),
        ("long-term direction using [project start](project-start.md).\n", "long-term direction.\n"),
        ("Durable sessions use\n`nobrainer-sessions` `RECEIVE_AUDIT`. If Dispatcher owns a queue, reconcile the\n",
         "If a queue\nis tracked, reconcile the\n"),
    ],
    f"{_FLOW}long-run-state.md": [
        ("under the Sessions startup contract; do not infer", "from the user; do not infer"),
        ("1. `nobrainer-team` maps each unit that qualifies for delegation to a bounded native assignment.\n"
         "2. If several delegated units form a queue, `nobrainer-dispatcher` computes the\n"
         "   ready set and bounded batch.\n"
         "3. MAIN spawns each bounded unit as a native subagent; only for owner-authorized\n"
         "   visible sessions does `nobrainer-sessions` create/reuse exact sessions, check\n"
         "   identity and writer state, and send each unit.\n"
         "4. Dispatcher may record `READY -> SENT` only from the send receipt: the returned\n"
         "   native worker ID or Sessions' transport readback.\n\n"
         "The queued transitions are `Team -> Dispatcher SCHEDULE -> native subagent spawn\n"
         "-> Dispatcher DISPATCH` (default) and, for visible sessions:\n\n"
         "`Team -> Dispatcher SCHEDULE -> Sessions setup/delegate -> Dispatcher DISPATCH`\n\n"
         "On that path Sessions alone performs identity preflight and transport. On either\n"
         "path Dispatcher never duplicates the send or treats a planned assignment as delivered.\n",
         "1. `nobrainer-team` maps each unit that qualifies for delegation to a bounded native assignment.\n"
         "2. MAIN picks the units whose dependencies are done and whose write scopes do not overlap.\n"
         "3. MAIN spawns each one as a native subagent and marks it `SENT` only once the host returns\n"
         "   the worker's ID. A planned assignment is not a delivered one, and no unit is sent twice.\n"),
        ("When a worker reports, MAIN audits a native worker against its returned ID, and\n"
         "Sessions performs `RECEIVE_AUDIT` for a visible session, against the exact worker,\n"
         "host, checkout, commit, diff, tests, evidence and released writer state.\n"
         "If Dispatcher owns the queue, its reconcile step consumes that audited result\n"
         "before releasing dependencies.\n",
         "When a worker reports, MAIN audits the result against its returned ID, checkout, commit,\n"
         "diff, tests, evidence and released writer state before it starts the units that depend on it.\n"),
        ("Sessions owns the [restart protocol](../../nobrainer-sessions/references/session-restart.md):\n", "The restart protocol is:\n"),
    ],
    f"{_FLOW}model-routing.md": [
        ("MAIN keeps the model and effort selected by the user in every client. Use the\n"
         "[Codex adapter](codex-routing.md) only for Codex-specific capability discovery,\n"
         "not as a universal model preset. Client detection and model availability\n"
         "require readback. Use [Auto Fine Tune](../../nobrainer-auto-fine-tune/SKILL.md)\n"
         "when repeated work warrants measured route calibration.\n",
         "MAIN keeps the model and effort selected by the user in every client. Client detection\n"
         "and model availability require readback.\n"),
        (" ([prompt cache](prompt-cache.md)).", "."),
    ],
    "skills/can-do/SKILL.md": [
        ("read [the source map](references/sources.md) when", "read the source map in the canonical repository when"),
    ],
    "skills/nobrainer-research/SKILL.md": [
        ("official CLI before rendered browsing. Route to `nobrainer-browser` only when\n"
         "page rendering, interaction, DOM/network state or a browser trace is material.\n",
         "official CLI before rendered browsing. When page rendering, interaction or\n"
         "DOM/network state is material, say that this edition cannot check it.\n"),
        ("knowledge to `nobrainer-wiki` only when", "knowledge to the project's own wiki or docs only when"),
    ],
    "skills/nobrainer-review/SKILL.md": [
        ("requires none, a PR whose DoD is met on its head merges without asking (Gate 9).\n",
         f"requires none, a PR whose DoD is met on its head merges {ASK} (Gate 9).\n"),
        ("Use `nobrainer-skill-doctor` for a portfolio-wide audit of instruction and skill\n"
         "systems; this skill remains the owner of the exact change's final evidence gate.\n",
         "This skill owns the exact change's final evidence gate.\n"),
    ],
    "skills/nobrainer-spec-driven-development/SKILL.md": [
        ("Session topology is handled\nby `nobrainer-sessions`; implementation belongs", "Implementation belongs"),
    ],
    "skills/nobrainer-team/SKILL.md": [
        ("`nobrainer-dispatcher` owns\n"
         "queued readiness and backpressure. `nobrainer-sessions` owns authorized visible\n"
         "session identity, transport, checkout isolation, leases and receive-audit.\n",
         "MAIN owns the\norder of the units and the audit of what comes back.\n"),
        ("[Auto Fine Tune](../nobrainer-auto-fine-tune/SKILL.md)\n"
         "calibrates uncertain routes when useful; calibration is not a prerequisite to\nordinary native dispatch. ", ""),
        ("`nobrainer-dispatcher` activates only the current safe group; Team does not\nschedule it.\n",
         "MAIN activates only the current safe group.\n"),
        ("After a durable team plan passes, invoke `nobrainer-dispatcher` when a dependent\n"
         "queue or controlled batch needs scheduling, then invoke `nobrainer-sessions` to\n"
         "create or reuse exact visible sessions only under the\n",
         "After a durable team plan passes, MAIN starts each ready unit. Create or reuse a visible\nsession only under the\n"),
        ("curated addition through `nobrainer-autoimprove`.\n", "curated addition.\n"),
    ],
    "skills/nobrainer-build/SKILL.md": [
        ("   with the verdict `Ready` on the current head the PR merges without asking.\n",
         f"   with the verdict `Ready` on the current head the PR merges {ASK}.\n"),
    ],
    "skills/nobrainer-review/references/pr-definition-of-done.md": [
        ("8. Post the DoD report. With `Ready` on the current head, merge (Gate 9); otherwise\n"
         "   do its next action. Where merge-when-done is off, wait for the owner's decision.\n",
         "8. Post the DoD report. With `Ready` on the current head, ask the user to merge and merge\n"
         "   on their yes (Gate 9); otherwise do its next action.\n"),
        ("current head commit, the PR merges without asking anyone. The texts these gates\n",
         f"current head commit, the PR merges {ASK}. The texts these gates\n"),
        ("- [ ] The merge happens once gates 1 to 8 pass on the current head commit (verdict\n"
         "      `Ready`), without asking. `Not ready` or `Readiness unknown` never merges. Where\n"
         "      the project or user switched merge-when-done off (Flow `pr.auto_merge=false` or\n"
         "      a recorded deny), the merge waits for the owner's authorization.\n",
         "- [ ] The merge happens once gates 1 to 8 pass on the current head commit (verdict\n"
         "      `Ready`) and the user said yes to merging that pull request. `Not ready` or\n"
         "      `Readiness unknown` never merges.\n"),
        ("current head, the merge (gate 9) follows without asking.\n",
         f"current head, the merge (gate 9) follows {ASK}.\n"),
        ("- [ ] When the project waits for a review bot and none reviewed the head, a\n"
         "      [fallback review](fallback-review.md) may stand in for that bot, never for\n"
         "      human approvals.\n",
         "- [ ] When the project waits for a review bot and none reviewed the head, one independent\n"
         "      review of that head by a fresh reviewer may stand in for the bot, never for human\n"
         "      approvals. Post it on the PR with the head commit it covers.\n"),
    ],
    "skills/nobrainer-writing/SKILL.md": [
        ("`API request (cURL)`, `API response`", "`API request (HTTP)`, `API response`"),
        ("  `curl` command, including method, URL, all captured headers and body. Put the\n",
         "  raw HTTP request, including method, URL, all captured headers and body. Put the\n"),
        ("Read [references/research.md](references/research.md) only when changing this\n"
         "protocol, auditing its rationale or comparing another writing method. Ordinary\n"
         "writing runs should not spend context on the research record.\n", ""),
    ],
    "skills/nobrainer-writing/references/brief-artifacts.md": [
        ("API request (cURL), when applicable:\n```bash\n# Complete redacted curl command: method, URL, headers and body.\n",
         "API request (HTTP), when applicable:\n```http\n# Complete redacted raw request: method, URL, headers and body.\n"),
        ("- **API:** include a complete redacted `curl` request in one fenced code block\n",
         "- **API:** include the complete redacted raw HTTP request in one fenced code block\n"),
    ],
    "docs/PRIVACY.md": [(PRIVACY_OLD, PRIVACY_NEW)],
}
