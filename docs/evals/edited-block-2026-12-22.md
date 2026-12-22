# Does an update replace a rule the user wrote inside the managed block? (2026-12-22)

Question from #289: before an update, can the user tell a clean block of an earlier release from
one that holds their own rule, and is that rule safe?

## Experiment

A private Codex profile, `scripts/install.sh` and `scripts/install.py`, preview and `--apply`, no
model calls. Three instruction files:

1. **Clean**: the block v2.13.0 wrote.
2. **Own line**: the same block with one rule added before the end marker.
3. **Unknown**: the two markers around a text no release wrote.

| File | Before (`75f062e`) | After |
| --- | --- | --- |
| Clean | exit 0, `UPDATE`, block replaced, `.bak` copy | the same |
| Own line | exit 0, `UPDATE`, **rule removed**; only the diff and the `.bak` copy show it | exit 0, block left as it is, the rule named in a `NOTE`, a `HINT` says how to update |
| Unknown | exit 0, `UPDATE`, **text removed** | exit 0, block left as it is, the text named |

The daily-update contract did not close the gap: it tells the agent to preserve "dirty
instructions", but the preview called the block an ordinary `UPDATE`.

## Mechanism

`scripts/released_block_lines.txt` lists the 21 lines the releases from v2.0.0 to v2.15.5 wrote.
A line of the block that is in none of them, and is not a saved option, is the user's own. A
released line that a formatter wrapped counts as released. A test fails when a new wording is
missing from the list. The skills are still linked, so an own rule does not hold back the rest of
an update.

## Limits

- A released line the user deleted is not noticed: the update puts it back, and the `.bak` copy
  holds the earlier file.
- `install_personalization.py` without `--keep-options` still writes the default block, as documented.
