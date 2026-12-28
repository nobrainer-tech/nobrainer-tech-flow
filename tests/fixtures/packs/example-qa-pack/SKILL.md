---
name: example-qa-pack
description: "Use when a change needs the QA role's own check before it is called done: no test may be skipped without a reason. Worked example of a Flow role pack."
---

# example-qa-pack

The QA role on top of `nobrainer-tech-flow`. Load Flow first; it keeps the task, the
evidence and the gates. `FLOW` below is the scripts folder of that skill, and `PACK` is
this folder.

1. Ask Flow how the role enters: `python3 "$FLOW/flow_entry.py" --role qa`. On exit 3,
   put the question it prints to the user and pass the answer back with `--answer`.
2. `take-over`: list the skipped tests that exist today with
   `python3 "$PACK/checks/skipped.py"` and agree with the user which ones stay.
   `verify-change`: go to step 3. `maintain`: report the list and change nothing.
3. Commit, then file the check under the role's section of the evidence:
   `python3 "$FLOW/flow_evidence.py" record --section qa --name skipped-tests -- python3 "$PACK/checks/skipped.py"`.

The role is done when `python3 "$FLOW/flow_evidence.py" section --role qa` shows
`skipped-tests` with exit 0 at the current commit and nothing in `missing`. A skip that has
a reason passes; do not delete a test to make the check pass.
