# Instruction-line checks

Current agent models follow each line of an instruction file closely, so a line written
for a weaker model can now block routine work or cost tokens. Check every instruction
line the agent loads (project files, skills, agent definitions, memory and notes,
routine prompts) for these patterns. Tool- and model-specific checks live in the
adapters (for Claude Code: `adapters/claude-code/instruction-files.md`).

| Pattern | Risk | Recommended change |
|---|---|---|
| An absolute "never X" or "always Y" with no scope or reason | Treated as absolute; blocks routine work the author did not mean | Give scope and reason: "ask before deleting files outside the task folder" instead of "never delete files". Keep an owner's deliberate absolute rule (credentials, spending, publishing) and add its reason. |
| A stale caution in memory or notes ("never retry", "stop at the first error") | Followed long after its reason expired | Delete it when the reason no longer holds; otherwise narrow it and date it. |
| Vague autonomy ("be proactive", "act freely") | Too vague to change behaviour | List the routine steps that need no approval. |
| A broad approval category ("ask before anything external") | The agent holds back routine work | Name the exact risky or irreversible actions. |
| A standing "always delegate" or "use subagents" line | Over-delegation and cost | State when delegation pays and what it costs, or remove it. |
| A hard style limit ("at most 20 words per sentence") | Followed literally; reports become choppy | Remove it; describe the reader and the report shape instead. |
| Structure written for older models: verification rituals, per-step review, scripted reasoning, booster words, fixed steps, forced delegation, too-small or hidden budgets | Costs tokens with no accuracy gain on current models | Apply Anthropic's [unhobbling criteria](unhobbling.md) and measure before and after. |
| Two files that disagree, or a file that disagrees with the code | A stale instruction often wins over the actual code | Treat it as a defect: fix the source of truth and point the other file to it. |

Report each finding as `file:line`, the quoted text, the pattern, the proposed change
and its trade-off (for example tokens or reduced caution). Propose changes to files
that hold someone else's decisions as a diff; apply them only with that person's yes.
Change one thing at a time where it can be measured (`nobrainer-autoimprove`).
