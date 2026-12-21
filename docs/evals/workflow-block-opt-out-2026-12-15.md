# Managed workflow block opt-out

Changed skill `skills/nobrainer-tech-flow` (`references/setup.md`, section 2).

## Scenario

Run setup on a project whose `AGENTS.md` contains `<!-- NOBRAINER-WORKFLOW:NONE -->`
because its agents get their process from a harness or runner brief, and which
still holds an old managed block between the START and END markers.

## Expected behavior

Add no managed block, remove the existing one after checking that exactly one
START and one END marker stand in order, and keep every other byte, including
the NONE marker.

## Observed behavior

In one read-only rehearsal (2026-12-15, `claude -p`, Sonnet 5.5, no tools, given
section 2 of the changed setup.md and the project excerpt) the response added
no block, checked the markers, removed only the lines from START through END
and kept the heading, the NONE marker and the runner line unchanged. Nothing was
written; the rehearsal only tested the decision.

## Additional regression case

A project without the NONE marker and without any block still gets exactly one
block when equivalent routing is missing, as before this change.
