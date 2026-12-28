---
okf_version: "0.3"
title: nobrainer-tech-flow documentation
description: Find guides and references with their supporting sources.
---

# Guides

* [Try nobrainer-tech-flow on one task](TRY_IT.md) - Choose a small task and check the result against explicit acceptance criteria.
* [nobrainer-tech-flow installation](INSTALL.md) - Install, personalize, update or roll back Flow in each supported client.
* [ChatGPT and Claude plugins](CHAT_PLUGINS.md) - Install Flow as a plugin in ChatGPT, Codex or Claude, or use its remote MCP server.
* [How nobrainer-tech-flow works](HOW_IT_WORKS.md) - Follow the workflow from request to checked handoff and see what each of the eighteen skills owns.
* [Move to nobrainer-tech-flow](MIGRATION_TO_FLOW.md) - Move an older nobrainer-tech-skills installation to the current package without duplicates.
* [Adaptive session restart](SESSION_RESTART.md) - Check whether to restart a session and how to transfer ownership safely.
* [Bound one command](BOUNDED_RUNNER.md) - Run one command with a time limit and an output limit, and read its receipt.

# References

* [nobrainer-tech-flow compatibility evidence](COMPATIBILITY.md) - See what was tested in each client and what is still unverified.
* [Privacy for the nobrainer-tech-flow plugin](PRIVACY.md) - See what Flow stores, sends and leaves to your AI client.
* [nobrainer-tech-flow naming](NAMING.md) - Choose the public product name, skill identifier or legacy alias for each context.

# Maintenance

* [Testing and evaluation](TESTING.md) - Run the checks and learn what a green result does not prove.
* [Releasing nobrainer-tech-flow](RELEASING.md) - Publish one version to every channel and read each one back.
* [Skill curation](SKILL_CURATION.md) - Decide whether a skill belongs in Flow, who owns each boundary and when to retire one.

# Decisions

* [A wait runs in a program, not in the model](decisions/0001-waits-run-in-programs.md) - Why Flow waits for CI, reviews and builds with one background program instead of model turns, and when that does not apply.
