# Role packs

Read this when a role pack is installed, or to build one. A role pack (for example QA,
Dev or Business) adds one role to Flow's stages without a fork, so every Flow fix reaches
it. Its worked example is `tests/fixtures/packs/example-qa-pack/` in the Flow repository.

## Build one

A pack is a skill folder: a `SKILL.md` that says when and how the role works, any scripts
it needs, and a `flow-pack.json` that tells Flow what the role adds:

```json
{
  "flow_pack": 1,
  "name": "example-qa-pack",
  "role": "qa",
  "description": "Checks a change before it is called done.",
  "requires_flow": "2.16.0",
  "dod": ["No test is skipped without a reason: `$ python3 checks/skipped.py`"],
  "checks": ["quality"],
  "routines": [{"kind": "qa-nightly", "prompt": "routines/nightly.md"}]
}
```

| Key | Meaning |
|---|---|
| `flow_pack` | The manifest format, `1`. |
| `name`, `role` | `name` equals the folder name. `role` is kebab-case, at most 32 characters, and names the only state folder, `.nobrainer/<role>/`. |
| `requires_flow` | The oldest Flow release the pack works with. An older Flow refuses the pack with `PACK_NEEDS_FLOW` and that number, before it reads the other keys. Set it whenever the pack uses something a release added. |
| `dod` | Up to 20 one-line items in the [DoD format](tools.md#dod-format). `flow_tasks.py new` adds them to every task as `- [ ] [qa] ...`. With the `issues` tracker, add the lines `flow_packs.py dod` prints to the issue's DoD at SCOPE. The user may drop an item that does not apply, with the reason in the task. |
| `checks` | Up to 20 names of checks the role must record at the current commit (below). |
| `routines` | Up to 5 routine kinds, each `<role>-<name>` with a prompt file inside the pack ([routines](routines.md)). |

An unknown key is refused, so a typo is found. Permissions never come from a pack: a key
that names one is refused, and a pack asks the user's consent store
(`consent_store.py check`) like Flow does. Run `flow_packs.py check <folder>` in the
pack's own tests.

## Install one

Flow finds a pack beside its own skills without any setup. A pack that lives elsewhere,
such as in another plugin's folder or in the project, is registered once:

```bash
python3 <flow-skill-dir>/scripts/flow_packs.py add <pack folder>       # this project
python3 <flow-skill-dir>/scripts/flow_packs.py add <pack folder> --all-projects
python3 <flow-skill-dir>/scripts/flow_packs.py remove <pack name>
```

The registration is kept with the user's consents, never in the repository, so a commit
cannot add a pack to a clone. Adding a newer folder of the same name replaces the older
one. A registered pack that vanished or does not load is a problem Flow reports, and
`flow_tasks.py new` stops on it, so its checks never drop out unseen. For one process,
`NOBRAINER_FLOW_PACK_PATH` names folders to scan, separated like `PATH`.

A pack is a trusted extension, like any skill you install. These checks keep Flow's own
helpers inside the boundary; they are not a sandbox.

## Start: the entry mode

Before SCOPE the pack asks `flow_entry.py --role <role>` (`--json` for a script) how it
enters:

| Mode | When |
|---|---|
| `from-zero` | No code beyond a README, licence or ignore file. |
| `take-over` | Code, and no state of this role. |
| `verify-change` | A pending change: edits outside `.nobrainer/`, or commits not yet on the default branch. |
| `maintain` | Code the role knows, with nothing pending; in CI, every run with nothing pending. |

A role new to the project that meets a pending change cannot tell "take over" from
"verify this change". The script then exits 3 with one question. The answer goes back
through `--answer`, is stored under `entry` in `.nobrainer/<role>/state.json` beside the
pack's own keys, and holds only for that change: on its branch, until it is committed on
or merged into the default branch.

In GitHub Actions and GitLab CI the job's own variables name the branch and tell a pull
request from a scheduled run, because the checkout is often shallow and detached. Nobody
answers a question there: give the job `--answer verify-change`.

## Prove: the pack's section of the evidence

`flow_evidence.py record --section <role> --name <check> -- <command>` runs a check and
files it under the role. `report` prints it as `- section <role>:` for the current commit
only. A failing check, and a name from `checks` that nobody ran at this commit, both keep
the status from `done`. `flow_evidence.py section --role <role>` prints the section as
JSON, with the names still `missing`, and exits 1 with `SECTION_STALE` when the role's
newest record is from an older commit.

State goes only through `flow_packs.py write --role <role> --path <file>`. The hosted
`check_flow_evidence` tool holds no pack sections: its token and tool definitions have
fixed size budgets.

## What stays stable

Build on the manifest, the commands above, their exit codes, the capital-letter result
names and the JSON output: a change that breaks one comes with a new `flow_pack` number.
The Python functions behind them are internal and change without notice.
