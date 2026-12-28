"""Second attempt of compare.py, for the entry skill alone: more runs on fewer tasks.

usage: python3 compare_entry.py WORK_DIR OLD_REF NEW_REF [--workers 4]
OLD_REF and NEW_REF differ only in the progress text of skills/nobrainer-tech-flow/SKILL.md.

Fixed before any run:
- tasks: the odd-numbered done-gap tasks (D1, D3, D5, D7, D9), four runs each per version. D8, which every
  version fails, is not among them. Model, effort and prompt are those of compare.py.
- the new text passes when it solves at least as many of its 20 runs as old minus one, and its mean cost per run
  is at most 5% above old. Otherwise the old text stays.
- reported beside the rule, without a limit: runs that open with a line of text before the first tool call, and
  the median of the longest series of tool calls without a word to the user.
"""
import json
import statistics
import sys
from pathlib import Path

import compare

TASKS = ("D1", "D3", "D5", "D7", "D9")
compare.PARTS = {"build": (compare.build, [f"{t}-flowask-{n}" for n in (1, 2, 3, 4) for t in TASKS])}


def words_to_user(transcript: Path) -> tuple[bool, int]:
    """(text came before the first tool call, longest series of tool calls without text)."""
    opened, calls, silence, longest = False, 0, 0, 0
    for line in transcript.read_text(encoding="utf-8").splitlines():
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        if event.get("type") != "assistant" or event.get("parent_tool_use_id"):
            continue
        for block in event["message"].get("content") or []:
            if block.get("type") == "text" and block["text"].strip():
                opened, silence = opened or calls == 0, 0
            elif block.get("type") == "tool_use":
                calls, silence = calls + 1, silence + 1
                longest = max(longest, silence)
    return opened, longest


def main() -> None:
    compare.main()
    work = Path(sys.argv[1]).resolve()
    for arm in ("old", "new"):
        seen = [words_to_user(p) for p in sorted((work / arm / "runs").glob("*/turn1.jsonl"))]
        print(f"{arm}: opening line in {sum(o for o, _ in seen)}/{len(seen)} runs, "
              f"median longest silence {statistics.median(n for _, n in seen)} tool calls")


if __name__ == "__main__":
    main()
