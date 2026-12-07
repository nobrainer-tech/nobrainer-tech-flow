# Issue labels: source, type, priority, area

Read when filing, triaging or picking issues, or when setting up a repository's tracker.
Every issue carries exactly one label of each of four dimensions. The same four labels
in every repository let an autopilot pick, group and report work without reading each
issue in full.

| Dimension | Labels | What it answers |
|---|---|---|
| Source | `source:owner`, `source:agent`, `source:routine`, `source:review`, `source:customer`, `source:partner` | Who raised it: the owner, an agent while working, a scheduled routine or monitoring check, a code review, a buyer or user, a collaborator |
| Type | `type:fix`, `type:feature`, `type:core`, `type:docs` | What kind of change: a repair, new or changed behaviour for users, architecture, infrastructure, CI, dependencies or refactor, documentation or content only |
| Priority | `prio:P0`, `prio:P1`, `prio:P2`, `prio:P3` | How urgent: blocks work or sales now, today, normal, someday |
| Area | `area:<name>` | Which part of the repository; one area's issues share one PR |

Task files use the lines `SOURCE:`, `TYPE:`, `PRIORITY:` and `AREA:`.

## Areas come from the repository's layout

An area names one part of the repository that a change usually stays inside, so its
issues touch the same files. Start from the folder layout:
`flow_labels.py areas` proposes the top-level folders, and one level deeper inside
container folders (`apps/`, `packages/`, `services/`, `skills/`, `src/` and similar).
Rename or merge the proposals so each area is a unit people talk about (`checkout`,
`wiki`, `ci`), and add an area for work outside the code (`content`, `ads`) when the
repository has it. Keep the list short: too many areas leave nothing to bundle.

## Set up and check

```sh
python3 <flow-skill-dir>/scripts/flow_labels.py areas                         # proposed area names
python3 <flow-skill-dir>/scripts/flow_labels.py sync --areas checkout,wiki    # dry run
python3 <flow-skill-dir>/scripts/flow_labels.py sync --areas checkout,wiki --apply
python3 <flow-skill-dir>/scripts/flow_labels.py audit                         # open issues missing a label
```

`sync --apply` creates or updates the labels in the repository named by `origin` (never
the `GH_REPO` or `gh` default) and needs the `issues` consent for it. It never deletes a
label. `audit` reads every open issue of that repository and passes an issue only with
exactly one canonical label per dimension: a legacy `P2`, an unknown `source:boss` or two
`area:` labels count as gaps, although the queue still reads the older forms. When a repository already has older
labels for the same meaning (`bug`, `enhancement`, `P2`), move each open issue to the
standard label and leave the old label unused.

## Filing an issue

Set all four labels when you create the issue. The source is who raised the need, not
who typed it: an agent that files the owner's request writes `source:owner`; an agent
that files a defect it found writes `source:agent`. When a dimension is unclear, choose
the closest label and say why in one line of the issue; the queue names items that miss
one (`ADD_SOURCE`, `ADD_TYPE`, `ADD_PRIORITY`, `ADD_AREA`).

## One area at a time

The queue picks the most urgent ready item and, by default, up to five more ready items
of its area (`flow_queue.py next`, `--bundle N`, `--bundle 0` turns it off). They go into
one branch and one PR, one `Fixes #N` line each, and every item's DoD must pass on the PR
head before the merge. Items of different areas, and items without an area, are never
bundled, and neither is an issue an open PR already closes: it resumes on that PR. An item
that turns out to touch other files leaves the bundle and waits for a later run
([issue autopilot](issue-autopilot.md)).
