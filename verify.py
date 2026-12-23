"""Reproduce the checked-in examples using the standard library only."""

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def main():
    for script, reference in (
        ("ledger_mock.py", "smoke.jsonl"),
        ("join_counter.py", "join-output.txt"),
        ("budget.py", "estimate.json"),
    ):
        actual = subprocess.check_output(
            [sys.executable, "-S", str(ROOT / script)], cwd=ROOT, text=True
        )
        expected = (ROOT / "results" / reference).read_text(encoding="utf-8")
        if actual != expected:
            raise SystemExit(f"{script} differs from results/{reference}")
        print(f"OK  {reference}")

    data = json.loads((ROOT / "results/sizing.json").read_text(encoding="utf-8"))
    for scenario, totals in data["scenarios"].items():
        usage = totals["estimate"]
        for field in ("inputs", "outputs", "calls"):
            subtotal = sum(x[field] for x in totals["tracks"].values())
            if subtotal != usage[field]:
                raise SystemExit(f"{scenario} has inconsistent {field}")
    print("OK  sizing.json subtotals. Full replay requires the optional tokenizer.")


if __name__ == "__main__":
    main()
