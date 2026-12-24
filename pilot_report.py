"""Report all eight pilot trajectories. A report cannot approve the sweep."""

from pathlib import Path
import argparse
import json

from budget import PERIODS, Usage
from ledger import DEMO
from replay import audit
from stages import PILOT
from transfer import BLOCK


def pilot_report(folder, digest, *, model="synthetic", parser=None):
    trials = []
    usage = Usage()

    def observe(req, record):
        usage.add(record["input_tokens"], record["output_tokens"])

    def collect(cell, rows, n):
        if n != PERIODS or cell not in PILOT:
            raise ValueError("expected the eight pre-sweep pilot trajectories")
        last = rows[-1] if len(rows) == PERIODS else None
        late = [r for r in rows if r["transfer"]]
        attempts = [a for r in rows for a in r["attempts"]]
        trials.append(
            dict(
                cell=cell,
                attempted=len(rows),
                planned=n,
                exact=sum(r["exact"] for r in rows),
                one_step=sum(r["one_step"]["correct"] for r in rows),
                first_step=sum(r["attempts"][0]["one_step"]["correct"] for r in rows),
                balances=sum(r["balances"] for r in rows),
                regime=sum(r["regime"] for r in rows),
                terminal_exact=bool(last and last["exact"]),
                terminal_step=bool(last and last["one_step"]["correct"]),
                late_exact=sum(r["exact"] for r in late) / BLOCK,
                late_step=sum(r["one_step"]["correct"] for r in late) / BLOCK,
                syntax_failures=sum(a["syntax"] != "ok" for a in attempts),
                retries=len(attempts) - len(rows),
                terminal_or_incomplete=bool(rows[-1]["terminal"] or not last),
            )
        )

    run = audit(
        folder,
        digest,
        alphabet=DEMO,
        model=model,
        parser=parser,
        collect=collect,
        observe=observe,
    )
    if run["stage"] != "pilot" or len(trials) != len(PILOT):
        raise ValueError("pilot incomplete")
    groups = []
    for t, k in (("A", 4), ("A", 24), ("B", 7), ("B", 24)):
        subset = [v for v in trials if v["cell"][0] == t and v["cell"][3] == k]
        groups.append(
            dict(
                track=t,
                width=k,
                runs=len(subset),
                terminal_hits=sum(v["terminal_exact"] for v in subset),
                late_exact=sum(v["late_exact"] for v in subset) / len(subset),
                late_step=sum(v["late_step"] for v in subset) / len(subset),
            )
        )
    flags = []
    hits = sum(v["terminal_exact"] for v in trials)
    if hits <= 1:
        flags.append("zero or one true-state terminal hit across eight pilot runs")
    if any(g["terminal_hits"] == 0 and g["late_exact"] < 0.05 for g in groups):
        flags.append(
            "a track/width pair has no terminal hits and under 5% late accuracy"
        )
    if any(v["terminal_or_incomplete"] or v["syntax_failures"] for v in trials):
        flags.append("review syntax or early termination")
    return dict(
        run=run,
        synthetic=model == "synthetic",
        groups=groups,
        trajectories=trials,
        terminal_hits=hits,
        terminal_planned=len(PILOT),
        review_flags=flags,
        usage=None if model == "synthetic" else usage.summary(),
        action="Stop for sponsor review. Agree any floor remedy before a sweep.",
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("folder", type=Path)
    cli.add_argument("digest")
    cli.add_argument("output", type=Path)
    a = cli.parse_args()
    result = pilot_report(a.folder, a.digest)
    with a.output.open("x", encoding="utf8", newline="\n") as handle:
        json.dump(result, handle, indent=2)
        handle.write("\n")
    print(result["action"])
