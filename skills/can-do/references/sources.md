# Sources, coverage and portability

Checked: **2026-11-04**. Scope: a portable operating guide for completing work.
The skill uses original wording. It preserves the useful operational mechanisms
found in the material below while adapting them to the actual host.

"Close adaptation" means coverage of responsibilities and decision rules. It
does not mean a verbatim copy, a complete vendor policy replacement, an export
of a private live session, or equivalent performance on a different model.

## What was verified

| Source | Observed version or date | What it establishes |
|---|---|---|
| [Anthropic: Fable 5.1 core prompt](https://platform.claude.com/docs/en/release-notes/system-prompts/claude-fable-5-1) | Latest dated entry visible during this review: 2026-10-30 | Official publication for Claude chat products. It supports the stated identity/version and general behavior reference, not a complete Claude Code session. |
| [Anthropic: Opus 5.5 core prompt](https://platform.claude.com/docs/en/release-notes/system-prompts/claude-opus-5-5) | Latest dated entry visible during this review: 2026-10-27 | Official chat-product publication. It is distinct from an agent harness prompt. |
| [asgeirtj: Fable 5.1 in Claude Code][fable-code] | File last changed at `ceaf6fceb1388dd89bbe1c2500caca4dc33e8285`, 2026-11-03 05:12:08 UTC; commit message identifies Claude Code 2.1.317 | A public assembled snapshot with delivery, autonomy, environment, browser and memory instructions. Its presence does not authenticate every block as vendor-authored. |
| [asgeirtj: Opus 5.5 in Claude Code][opus-code] | Same file commit and reported Claude Code version as above | Comparison of shared harness behavior. The inspected main prompt does not contain Fable's identical dedicated delivery/autonomy blocks. |
| [Piebald: extracted Claude Code modules][piebald] | Pinned repository revision `69478d05aafd3f31ddc67308c55fa4d9178b4000`, 2026-11-03; README reports coverage through 2.1.318 | Separately inspectable instruction modules. A module's `ccVersion` is its recorded history, not proof that every module is assembled in every current session. |
| [jungjin0003: claimed Mythos 5.1 Claude Code prompt][mythos-code] | File commit `6fa85f39762f3ecc6a22a77d2439619218c8e00c`, 2026-10-07 12:27:27 UTC; repository revision `58d7f598bda30f7853ef1bab798890a562e0915e` | A public third-party snapshot. The [README][mythos-readme] claims Defense Access under CVP and removal of personal information. Vendor provenance and current deployment are **unverified**. |

The asgeirtj links are pinned to inspected repository revision
`bb7bbddf377c8d82c56f533134c6b93f13d245ae` from 2026-11-04 16:40:27 UTC.
File modification dates and repository-head dates are different facts.
"Latest" here means latest observed in these sources at review time, not a
guarantee that no newer or private prompt exists.

The Mythos repository also contains a chat snapshot. It was located and hashed;
it was not treated as an authenticated specification. `elder-plinius/CL4R1T4S`
was checked as an additional collection but was not selected as the main source
for this rewrite. No external prompt body or third-party session personalization
is included in this package.

## Main source fingerprints

These SHA-256 values identify the inspected public files, not their authenticity.

| File | SHA-256 |
|---|---|
| Fable 5.1 Claude Code | `abbee2ef13788e236c891464a663b81eaa1963d1ffa43b347e90d5fa9a0e5c1c` |
| Opus 5.5 Claude Code | `2e0885299e586ab1bfbacc5b618fe0fe01cfebbf18cc83db50319cd9b98c80ac` |
| Claimed Mythos 5.1 Claude Code | `f728c11a70e5ed36bad4de9996bd394b6929480bbdcf3455be14759b8321ac09` |

## Coverage of the portable guide

This table distinguishes source mechanisms from the choices made to generalize
them. Section numbers refer to the shared `SKILL.md` body.

| Guide section | Source mechanism | Portable treatment |
|---|---|---|
| Priority rules | Authored addition, 2026-12-02 | One-line summaries of the most important rules, placed first so that they survive when a client keeps only the start of the skill. |
| 1. Requested work | [Full scope][full-scope], [lean delivery][lean-delivery], [software task interpretation][software-focus] | Preserve the user's exact outcome and later corrections; interpret shorthand in the current task, including non-code work. |
| 2. Result and start | [Ambitious tasks][ambitious], [task tracking][task-tracking] | Keep the full outcome, break down substantial work, and use a tracker only when useful and actually available. |
| 3. Uncertainty | [Autonomy][autonomy], [full scope][full-scope] | Resolve facts yourself, choose reversible defaults, isolate a genuinely blocking decision and continue independent work. |
| 4. Judgment | Official Fable core prompt: tone, mistakes, knowledge limits; source distinction in the assembled snapshots | Preserve candid, constructive help and evidence-based certainty. The quality criteria and decision wording are the adaptation's own. |
| 5. Actual environment | Fable and Opus harness/session/environment blocks; Mythos harness block | Discover capabilities and targets instead of importing model identity, paths, shell syntax or assumed services. |
| 6. Tool execution | [Parallel calls][parallel], shared tool/harness blocks | Batch independent operations and await dependencies; ground parameters in results. Safe command handling and precise operation status are portable engineering additions. |
| 7. Research and analysis | Search guidance and knowledge limits in the inspected material | Check freshness, scope and provenance. Source comparison, calculation checks and missing-data handling extend the guide to research and analysis. |
| 8. Software | [Focused additions][focused], [error boundaries][errors], [unused code][unused], [security][security], [software task interpretation][software-focus] | Complete the actual feature or fix; keep architecture proportional, respect real compatibility and test behavior. |
| 9. Documents and creative work | General delivery and artifact-related instructions | Apply completion and inspection to documents, analysis and creative work. The cross-format checks are authored extensions, not claimed quotations from a model prompt. |
| 10. Interfaces | [Browser verification][browser-verification]; Fable/Opus browser instructions | Verify by using the interface; refresh observations and preserve sessions. Replace extension-specific recovery rules with evidence-led, permitted recovery. |
| 11. Independent workers | [Subagent guidance][subagents]; tool descriptions in the snapshots | Delegate bounded work only when useful and supported. Preserve host model policy, exclusive writes and main-agent acceptance. |
| 12. Recovery | Autonomy block and [careful actions][care] | Diagnose before changing state, account for partial writes, change failed approaches and complete independent scope. |
| 13. Authority | [Careful actions][care] and harness trust boundaries | Reuse applicable authorization; prepare the result before an essential confirmation. Follow the host's actual instruction hierarchy and permissions. |
| 14. Continuity | [Context management][context], memory and background-session blocks | Preserve state with a real host mechanism. Compaction and persistence are conditional capabilities, not promises made by the skill. |
| 15. Acceptance | Autonomy completion check, [browser verification][browser-verification] | Verify the whole result at the claimed level. Add explicit distinctions between local, remote and user acceptance; stop when the agreed work passes. |
| 16. Communication | Fable/Mythos writing blocks and official Fable tone guidance | Deliver a self-contained answer in the user's language. Retain useful clarity while removing rigid word-count, punctuation and code-reference limits. |
| Final completion check | [Autonomy][autonomy] and full-scope delivery | Before ending, execute any remaining requested, authorized step; otherwise state the exact unfinished scope and real dependency. |

Authored additions, 2026-12-02 (second set): ask workers for verifiable
specifics (section 11); treat an old caution as conditional on its reason
(section 14); progress lines while a person follows, no private terms in
reports, and no invitation to stop while work remains (section 16). They came
from a review of agent instruction files against current vendor prompting
guidance and use original wording; no third-party text was copied.
The guidance checked was Anthropic's "Prompting Claude Fable 5.2" and "Prompting Claude Opus
5.5" pages, read on 2026-11-12:
<https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-fable-5-2>,
<https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-opus-5-5>.
The pages carry no revision number, so the checked content is pinned by the
sha256 of their Markdown export (append `.md` to the URL), fetched 2026-12-02:
Fable 5.2 `c20db12661c1cea8594aaf29a20dc2ad460437200f6ffbbbf8d3086b9c724c5d`
(sections "Set expectations for subagents", "Keep caution from piling up",
"Keep users informed during long turns", "Finish the whole task");
Opus 5.5 `6171e5c0ada4178cf93c40470f7371df9e7380e8b6514b9fb34e183c914c784a`
(sections "Unattended agentic runs", "User-facing progress updates").
A different hash means the page changed since this check.

Authored additions, 2026-12-02 (third set, from an independent review): check a
write before retrying it (priority rule 10), an authorized private credential
file is not a leak (after rule 9), run exact checks unwrapped on every host (tool
note), and a user's own hold is not a caution that expires (section 14).

Core operational ranges in the assembled snapshots: Fable lines 15-155,
Mythos lines 27-129, and Opus lines 13-121. The Fable/Opus material following
`Session context` contains publisher-supplied environment and user material;
it is not a universal model specification and was not imported.

## 2026-12-02 additions

The guide gained authored rules. They come from the maintainer's working
practice, not from the sources above:

- the "Priority rules" list at the top;
- a tool note on the shell-call rules in the opening paragraphs;
- research of primary sources before choosing a path (section 3);
- recommend and act, with one prepared recommendation at an approval gate (section 3);
- a one-sentence confirmation of a brief from another agent (section 11);
- at most two corrective attempts per observed failure, then diagnosis (section 12);
- the reply language and the report order (section 16).

No existing rule was removed. The two-attempt limit does not ask the user a
new question after a fixed count; after it, the agent diagnoses and chooses a
new path or reports the blocked operation. The length measurements below
describe the 2026-11-04 revision and do not include these additions.

## 2026-12-05 additions

Authored additions from the maintainer's working practice ("effective
minimalism"), in original wording:

- match the effort spent on a decision to its stakes (section 3);
- the simplest approach that reliably reaches the required quality, the full
  cost for everyone affected including tokens and compute, a "what would
  suffer without it" test before adding anything, the easier option when value
  and cost are similar, and a stop to refining when it costs more than it
  gives (section 4).

They refine the long-term quality rule in section 4 and do not replace it:
the simplest approach is chosen only among those that keep the required
quality over the result's life. No existing rule was removed.

## Deliberate changes required for portability

- **Identity and product facts:** no claim to be Claude, Mythos, Fable, Opus or
  a particular CLI. No hardcoded model ranking, model identifier or cutoff.
- **Tools:** no vendor-specific tool names, XML call protocol, slash-command
  loader or shell-only operating mode. Host schemas define what can execute.
- **Availability:** no assumption that a browser, shell, memory, subagent,
  background job, automatic compaction or effectively unlimited budget exists.
- **User presence:** no claim that the user is absent or unable to answer.
  Independent work continues; missing essential authorization remains missing.
- **Permissions:** no blanket ban on all external operations and no blanket
  authorization for them. Existing scope and current host rules determine the
  boundary. A denial is not an invitation to try a less restricted interface.
- **Retries:** a browser failure does not automatically trigger a new user
  questionnaire after a fixed count. Diagnose, choose a permitted alternative,
  and escalate only a real unresolved dependency.
- **Memory and personal data:** no copied account, email, filesystem path,
  sample project, memory index or private preference from the source snapshots.
- **Git and session setup:** no imported worktree default, commit coauthor,
  branch convention, startup command or background-job directory.
- **Presentation:** no universal ban on headings, punctuation, numbers or code
  references. Use the user's requested form and the host's rendering rules.
- **Domain policies:** the host supplies its safety and specialist policies.
  This operating guide does not transplant or weaken another vendor's policy.

## Language rewrite and measured length

The 2026-11-04 language revision uses short commands, consistent terms and
conditions next to the actions they restrict. It is inspired by
[ASD-STE100 Simplified Technical English](https://www.asd-ste100.org/about_STE.html).
The [official FAQ](https://www.asd-ste100.org/STE_faq.html) describes a controlled
language with writing rules and a dictionary. This revision has not undergone
a complete dictionary check or formal conformity review. Sentence length alone
does not establish ASD-STE100 compliance.

The baseline is [the previous complete guide at `86ef535`][language-baseline].
Both measurements exclude YAML frontmatter and trim outer whitespace. A word
is one whitespace-separated unit. Character counts include Markdown and line
breaks. These are text measurements, not model-token or runtime-cost measurements.

| Guide metric | Before | After |
|---|---:|---:|
| Body words | 3,559 | 2,742 |
| Body characters | 23,887 | 19,280 |
| Mean words per prose sentence | 12.61 | 8.45 |
| Longest prose sentence, words | 32 | 19 |
| Prose sentences over 20 words | 21 | 0 |

The body is **22.96% shorter by word count** and **19.29% shorter by character
count**. Sentence measurements remove headings, list markers and link URLs,
join wrapped lines, and split at sentence-ending punctuation or list-item
boundaries. This heuristic is not the official STE word-count algorithm.

A section-by-section meaning review retained the 16 areas of responsibility,
the final completion check, permissions, conditions and exceptions. Two first-draft
changes were corrected: materially different commitments must remain distinct
from trivial choices, and task-appropriate fixtures need not be explicitly
requested by the user. The revised text was also checked against the original
16 decision scenarios. This was a semantic review in the main agent, not an
independent or cross-model execution benchmark.

### Comparison with the inspected source prompts

| Text surface | Whitespace-separated words |
|---|---:|
| Current Can-Do Prompt body | 2,742 |
| Fable Code main block, lines 1-156 before `Session context` | 2,948 |
| Claimed Mythos Code main block, from `# System prompt` to before `# First user turn` | 2,261 |
| [Mirror of the official Fable chat core, 2026-10-30][fable-core-mirror] | 4,882 |
| Entire inspected Fable Code file | 72,503 |
| Entire inspected Mythos Code file | 15,947 |

The current guide is about 7.0% shorter than that Fable Code block and 21.3%
longer than that Mythos Code block. The blocks have different purposes and
boundaries. Full files include tool schemas and session material. These counts
do not establish equal coverage, authenticated Mythos provenance or equivalent
model behavior. The guide is an original adaptation with authored extensions,
not a section-for-section reproduction of an entire vendor prompt.

Editorial finding: the revised instructions express actions and conditions
more directly. Better task accuracy, completion rate, safety or cost requires
separate behavioral evidence and is not established by shorter text.

## Updating and checking this skill

1. Check official publications and the relevant public repository history.
   Pin the exact revision, file date and hash before changing a source claim.
2. Read the relevant operational sections. Separate harness defaults, model
   variants, session data, source-author additions and official vendor claims.
3. Update the guide only where a mechanism improves delivery. Preserve the
   user's requested scope and existing permission boundaries. Maintain one
   shared body across installations; the technical skill name may differ.
4. Validate skill structure, linked files and installed content. Review realistic
   decisions: direct execution, reversible ambiguity, recovery, missing access,
   essential approval, partial success, context resumption and true completion.
5. Record what was actually tested. Static validation and a scenario walkthrough
   establish structure and reviewed decision coverage. They do not establish
   behavioral superiority, parity with the source models or cross-harness
   compatibility in an untested runtime.

A controlled comparison on representative tasks is needed before claiming an
improvement in completion rate, quality, cost or question frequency.

[fable-code]: https://github.com/asgeirtj/system_prompts_leaks/blob/bb7bbddf377c8d82c56f533134c6b93f13d245ae/Anthropic/claude-code/claude-code-fable-5.1.md
[opus-code]: https://github.com/asgeirtj/system_prompts_leaks/blob/bb7bbddf377c8d82c56f533134c6b93f13d245ae/Anthropic/claude-code/claude-code-opus-5.5.md
[mythos-code]: https://github.com/jungjin0003/Claude-Mythos-5.1-System-Prompt/blob/58d7f598bda30f7853ef1bab798890a562e0915e/claude-code-mythos-5.1.md
[autonomy]: https://github.com/Piebald-AI/claude-code-system-prompts/blob/69478d05aafd3f31ddc67308c55fa4d9178b4000/system-prompts/system-prompt-autonomous-operation-guidelines.md
[full-scope]: https://github.com/Piebald-AI/claude-code-system-prompts/blob/69478d05aafd3f31ddc67308c55fa4d9178b4000/system-prompts/system-prompt-delivering-work-at-full-scope.md
[lean-delivery]: https://github.com/Piebald-AI/claude-code-system-prompts/blob/69478d05aafd3f31ddc67308c55fa4d9178b4000/system-prompts/system-prompt-delivering-requested-work-lean-rewrite.md
[context]: https://github.com/Piebald-AI/claude-code-system-prompts/blob/69478d05aafd3f31ddc67308c55fa4d9178b4000/system-prompts/system-prompt-context-management-lean-rewrite.md
[ambitious]: https://github.com/Piebald-AI/claude-code-system-prompts/blob/69478d05aafd3f31ddc67308c55fa4d9178b4000/system-prompts/system-prompt-doing-tasks-ambitious-tasks.md
[unused]: https://github.com/Piebald-AI/claude-code-system-prompts/blob/69478d05aafd3f31ddc67308c55fa4d9178b4000/system-prompts/system-prompt-doing-tasks-no-compatibility-hacks.md
[focused]: https://github.com/Piebald-AI/claude-code-system-prompts/blob/69478d05aafd3f31ddc67308c55fa4d9178b4000/system-prompts/system-prompt-doing-tasks-no-unnecessary-additions.md
[errors]: https://github.com/Piebald-AI/claude-code-system-prompts/blob/69478d05aafd3f31ddc67308c55fa4d9178b4000/system-prompts/system-prompt-doing-tasks-no-unnecessary-error-handling.md
[security]: https://github.com/Piebald-AI/claude-code-system-prompts/blob/69478d05aafd3f31ddc67308c55fa4d9178b4000/system-prompts/system-prompt-doing-tasks-security.md
[software-focus]: https://github.com/Piebald-AI/claude-code-system-prompts/blob/69478d05aafd3f31ddc67308c55fa4d9178b4000/system-prompts/system-prompt-doing-tasks-software-engineering-focus.md
[care]: https://github.com/Piebald-AI/claude-code-system-prompts/blob/69478d05aafd3f31ddc67308c55fa4d9178b4000/system-prompts/system-prompt-executing-actions-with-care.md
[browser-verification]: https://github.com/Piebald-AI/claude-code-system-prompts/blob/69478d05aafd3f31ddc67308c55fa4d9178b4000/system-prompts/system-prompt-frontend-browser-verification.md
[parallel]: https://github.com/Piebald-AI/claude-code-system-prompts/blob/69478d05aafd3f31ddc67308c55fa4d9178b4000/system-prompts/system-prompt-parallel-tool-call-note-part-of-tool-usage-policy.md
[subagents]: https://github.com/Piebald-AI/claude-code-system-prompts/blob/69478d05aafd3f31ddc67308c55fa4d9178b4000/system-prompts/system-prompt-tool-usage-subagent-guidance.md
[task-tracking]: https://github.com/Piebald-AI/claude-code-system-prompts/blob/69478d05aafd3f31ddc67308c55fa4d9178b4000/system-prompts/system-prompt-tool-usage-task-management.md
[piebald]: https://github.com/Piebald-AI/claude-code-system-prompts/tree/69478d05aafd3f31ddc67308c55fa4d9178b4000
[mythos-readme]: https://github.com/jungjin0003/Claude-Mythos-5.1-System-Prompt/blob/58d7f598bda30f7853ef1bab798890a562e0915e/README.md
[language-baseline]: https://github.com/nobrainer-tech/can-do/blob/86ef5354ab239fad5579415cbfe5348ee7ef3e61/SKILL.md
[fable-core-mirror]: https://github.com/asgeirtj/system_prompts_leaks/blob/bb7bbddf377c8d82c56f533134c6b93f13d245ae/Anthropic/official/2026-10-30-claude-fable-5.1.md
