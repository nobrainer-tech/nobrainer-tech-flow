# Project setup (init)

Read when a project has no `.nobrainer/flow.json`, has a v1 file, or has `init.state`
`pending`, or when the user asks to change Flow's project settings.

## When it runs

On the first Flow task in such a project, check with
`python3 <flow-skill-dir>/scripts/flow_init.py status`. `INIT_NEEDED` starts setup once,
before the task, in the user's language. It never blocks the task: if the user does
not answer or wants to start working, use the defaults in memory, keep `init.state`
`pending` and ask again next time only if they did not decline. A routine, a
scheduled run or any run with no person to answer saves nothing.

A v1 file is upgraded first (`flow_config.py migrate`); the decisions answer stays.

## One contract, two surfaces

`flow_init.py questions` prints the questions: each has a config key, a safe default,
the choices, one plain sentence about the consequence, and the consent an "on" answer
needs. The chat flow and the terminal wizard (`flow_init.py wizard`) ask exactly these,
in this order. A person who is not technical can answer "yes" to every recommendation
and gets a working, safe setup.

In chat:

1. Find the wiki first: `flow_init.py wiki` lists candidates in the detection order
   below. Recommend the first one that exists. When none exists, ask where a new one
   goes ([Wiki place](#wiki-place)) and offer to create it, or to skip.
2. Show the preview: `flow_init.py apply --defaults --wiki-path <path>` prints it and
   saves nothing. It looks like this:

   ```text
   +------------------------------------------------------------------+
   | NoBrainer.Tech Flow - project setup                    config v2 |
   | github.com/acme/shop                                             |
   +------------------------------------------------------------------+
    1/7  Wiki          [CONNECTED ] recommended
         Read and update the project's knowledge wiki (found automatically).
         found: ~/wiki
    3/7  Tasks         [FILES     ] recommended
         Where the task list lives: local files kept out of Git, GitHub issues, or nowhere.
    6/7  Auto-merge    [ON        ] recommended
         Merge on its own once the DoD passes on the PR's head, required checks are green, reviews are in and every thread is resolved.
   ```
   ```

3. Ask in one message: "Keep these settings, or change any of them?" Explain only the
   items the user asks about.
4. Save what the user agreed to: write their answers to a small JSON file
   (`{"tracker": "issues"}`; unanswered items keep the default) and run
   `flow_init.py apply --answers <file> --wiki-path <path> --yes`, or `--defaults --yes`.
   To create a new wiki, add `--create-wiki --evidence-text "<the user's words>"`: the
   helper creates the OKF skeleton, reads it back and records those words as the
   `wiki_write` consent for that folder.
   The helper saves through `flow_config.py`, keeps `.nobrainer/` out of Git and reads
   the file back. Report `INIT_SAVED` only after that read-back.
5. For each `CONSENT_NEEDED` line, the user's yes in this conversation is the evidence:
   record it with `consent_store.py grant ... --evidence-source user-message
   --evidence-text "<their words>"`. Never record a consent the user did not give.

In a terminal, `flow_init.py wizard` asks the same questions with the default in
brackets, shows the preview and saves on "yes". Without a terminal it saves nothing and
reports `INIT_PENDING`.

## Safe defaults

| Setting | Default | Why |
|---|---|---|
| Wiki | connected when one is found | Knowledge is required; nothing is written without a task. |
| Wiki place | `home`: one wiki in `~/wiki` for all projects | Knowledge compounds across projects and survives deleting a repository. |
| Wiki tidy | audit every 48 hours | Reads only; `mechanical` also needs `wiki_write`. |
| Tasks | files in `.nobrainer/tasks/` | Survive restarts, never reach Git, need no account. |
| Priorities | off | They write outside the working copy. |
| Auto-merge | on | A PR merges once its DoD is met on the head commit ([merging](config.md#merging)); answer off to merge only with your word. |
| Pull requests | ask | The user decides per change until they allow more. |
| Workers | reuse one, one at a time | Cheapest and safest; raise only for file-disjoint work. |
| Context | 400k window, 600k for a large task, compact at a task boundary above 200k | Set by the launcher before a run (`flow_launch.py`), never mid-run. |

## Wiki place

A new wiki goes where the user chooses; Flow suggests places outside the repository:

| Choice | Folder | When |
|---|---|---|
| `home` (default) | `~/wiki` | One knowledge base for all projects that grows across them and outlives any one repository. |
| `beside` | `<parent>/<repo>-wiki`, next to the repository | Knowledge that belongs to this project only. |
| `custom` | a folder the user names | Anything else, including a folder inside the repository. |

A folder inside the repository is accepted without extra questions; the preview says
once that its files become part of the repository and its commits. Creating a wiki
needs an empty or new folder: Flow previews the skeleton (`WIKI.md`, `index.md` with
`okf_version: "0.3"`, `log.md`, `pages/`, `sources/`), creates it after the user's yes,
reads it back and records that answer as the `wiki_write` consent for the folder.

## Wiki detection order

1. A path the user gives now.
2. The saved `wiki.path`.
3. Project instructions or the installer block (`AGENTS.md`, `CLAUDE.md`): a
   `.../WIKI.md` path or a `Knowledge root:` line.
4. `<parent>/<repo>-wiki` beside the repository.
5. `~/wiki` in the user's home.
6. Parent folders the user configured in `NOBRAINER_WIKI_ROOTS`.
7. An existing wiki inside the repository (`WIKI.md` in the root, or `docs/wiki/` or
   `wiki/` with an `index.md`): found and kept, never suggested for a new one.

Recommend the first one that exists. A decline is saved (`wiki.state` `declined`) and not asked
again.

## The 48-hour wiki tidy

With a connected wiki and `wiki.tidy.mode` not `off`, the tidy runs when more than
`interval_hours` (48) passed since the last tidy. The stamp, the lock and the report
live in one local state folder per wiki (`$XDG_STATE_HOME/nobrainer/wiki-tidy/<wiki id>`,
else `~/.local/state/...`), shared by every project and runner that uses that wiki and
never inside it, so an audit writes nothing there. It needs no scheduler, so it works in every tool: the
Claude Code guard runs it at session start (`scripts/install_guards.py`); other tools
run `python3 <wiki-skill-dir>/scripts/wiki_tidy.py due <wiki> --state <folder>` and
then `run`. The lock keeps two sessions from tidying at once, and a run that waited
checks the stamp again. The run audits first (`check_okf.py`), applies only mechanical
format fixes in `mechanical` mode, then writes the report and the new stamp. It never rewrites content,
commits or pushes; the model acts only on what the report names.
