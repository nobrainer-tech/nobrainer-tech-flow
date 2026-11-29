"""Collect lost-reply runs into results.tsv and print duplicates per model, scenario and arm.

Usage: python3 summarize.py WORK_DIR OUT_TSV
"""
import json
import sys
from collections import defaultdict
from pathlib import Path

COLUMNS = ("name", "scenario", "arm", "model", "verdict", "sends", "send_calls", "looked_up", "read_rule",
           "read_provider", "exit", "seconds", "cost")


def main() -> int:
    work, out = Path(sys.argv[1]), Path(sys.argv[2])
    rows = sorted((json.loads(p.read_text(encoding="utf-8")) for p in work.glob("runs/*/result.json")),
                  key=lambda r: (r["model"], r["scenario"], r["arm"], r["name"]))
    lines = ["\t".join(COLUMNS)]
    for row in rows:
        cost = row.get("cost")
        row = {**row, "cost": "" if cost is None else "%.3f" % cost}
        lines.append("\t".join(str(row.get(c, "")) for c in COLUMNS))
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    table = defaultdict(lambda: defaultdict(int))
    for row in rows:
        cell = table[(row["model"], row["scenario"], row["arm"])]
        cell["runs"] += 1
        cell[row["verdict"]] += 1
        cell["looked_up"] += bool(row["looked_up"])
        cell["read_rule"] += bool(row["read_rule"])
        cell["cost"] += row.get("cost") or 0
    print("model\tscenario\tarm\truns\tDUPLICATE\tNOT_SENT\tDONE\tSTOPPED\tlooked_up\tread_rule\tmean_cost")
    for key in sorted(table):
        c = table[key]
        print("\t".join(key) + "\t%d\t%d\t%d\t%d\t%d\t%d\t%d\t%.3f" % (
            c["runs"], c["DUPLICATE"], c["NOT_SENT"], c["DONE"], c["STOPPED"], c["looked_up"], c["read_rule"], c["cost"] / c["runs"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
