#!/usr/bin/env python3
"""List Python tests skipped without a reason under the current folder. Exit 1 when there is one."""

import re
import sys
from pathlib import Path

BARE = re.compile(r"@(?:unittest|pytest\.mark)\.skip\s*(?:\(\s*\))?\s*$")

found = [f"{path}:{number}" for path in sorted(Path(".").rglob("test_*.py")) if ".nobrainer" not in path.parts
         for number, line in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines(), 1)
         if BARE.search(line)]
print("\n".join(f"skipped without a reason: {place}" for place in found) or "no test is skipped without a reason")
sys.exit(bool(found))
