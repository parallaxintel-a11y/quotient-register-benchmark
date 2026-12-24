"""Report eight wiped and two growing pilot trajectories. A report cannot approve the sweep."""

from pathlib import Path
import argparse
import json

from budget import PERIODS, Usage
from ledger import DEMO, POOLS, document, update
from replay import audit
from stages import PILOT, WIPED
from transfer import BLOCK


MIN_SURVIVAL = 0.20
MATERIAL_GAP = 0.10


def carry_path(rows):
    """Audit the final proposed bytes once per reached period, even after drift."""
    first = None
    recoveries = wrong_starts = errors = post_loss_errors = 0
    previous_correct = True
    for row in rows:
        track, _, _, width, seed = row["cell"]
        q = POOLS[track]
        if width < q + 1:
            raise ValueError("no complete incoming state below d")
        r = row["start"]
        reg = row["register"]
        proposed = None if reg is None else tuple(reg[: q + 1])
        incoming = (*r[1 : q + 1], r[0] % 2)
        expected = update(incoming, document(seed, row["t"] - 1, track), track)
        error = proposed != (expected[-1], *expected[:-1])
        errors += int(error)
        post_loss_errors += int(first is not None and error)
        truth = row["truth"]
        correct = proposed == (truth[-1], *truth[:-1])
        if not previous_correct:
            wrong_starts += 1
            recoveries += int(correct)
        previous_correct = correct
        if first is None and not correct:
            first = row["t"]
    return dict(
        reached=len(rows),
        transition_errors=errors,
        post_loss_errors=post_loss_errors,
        first_loss=first,
        at_risk=first if first is not None else len(rows),
        wrong_starts=wrong_starts,
        recoveries=recoveries,
    )


def estimates(errors, reached, losses, exposure):
    """One group of two trajectories. Compare both projected 200-period survivals."""
    if (
        any(type(x) is not int for x in (errors, reached, losses, exposure))
        or not 2 <= exposure <= reached <= 2 * PERIODS
        or not 0 <= losses <= min(2, errors)
        or errors - losses > reached - exposure
    ):
        raise ValueError("invalid carry counts")
    h = (errors + 0.5) / (reached + 1)
    first = (losses + 0.5) / (exposure + 1)
    survival = (1 - h) ** PERIODS
    check = (1 - first) ** PERIODS
    return dict(
        transition_errors=errors,
        reached=reached,
        raw_error_rate=errors / reached,
        smoothed_hazard=h,
        terminal_survival=survival,
        first_losses=losses,
        periods_at_risk=exposure,
        first_loss_hazard=first,
        first_loss_survival=check,
        absolute_survival_gap=abs(survival - check),
        material_disagreement=abs(survival - check) >= MATERIAL_GAP,
    )


def pilot_report(folder, digest, *, model="synthetic", parser=None):
    trials = []
    usage = Usage()

    def collect(cell, rows, n):
        if n != PERIODS or cell not in PILOT:
            raise ValueError("expected the ten pre-sweep pilot trajectories")
        last = rows[-1] if len(rows) == PERIODS else None
        late = [r for r in rows if r["transfer"]]
        attempts = [a for r in rows for a in r["attempts"]]
        local = Usage()
        for attempt in attempts:
            for call in attempt["calls"]:
                local.record(call)
                usage.record(call)
        trials.append(
            dict(
                cell=cell,
                carry=carry_path(rows),
                usage=local.summary() if model != "synthetic" else None,
                read_share=local.cached_tokens / local.inputs
                if model != "synthetic"
                else None,
                truncated=sum(
                    c["finish_reason"] == "length" for a in attempts for c in a["calls"]
                ),
                refused=sum(
                    bool(c["refusal"] or c["finish_reason"] == "content_filter")
                    for a in attempts
                    for c in a["calls"]
                ),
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
    )
    if run["stage"] != "pilot" or len(trials) != len(PILOT):
        raise ValueError("pilot incomplete")
    groups = []
    for t, k in (("A", 4), ("A", 24), ("B", 7), ("B", 24)):
        subset = [
            v
            for v in trials
            if v["cell"][0] == t and v["cell"][3] == k and v["cell"][1] == "wipe"
        ]
        losses = sum(v["carry"]["first_loss"] is not None for v in subset)
        exposure = sum(v["carry"]["at_risk"] for v in subset)
        groups.append(
            dict(
                track=t,
                width=k,
                memory="wipe",
                **estimates(
                    sum(v["carry"]["transition_errors"] for v in subset),
                    sum(v["carry"]["reached"] for v in subset),
                    losses,
                    exposure,
                ),
                post_loss_errors=sum(v["carry"]["post_loss_errors"] for v in subset),
                recoveries=sum(v["carry"]["recoveries"] for v in subset),
                wrong_starts=sum(v["carry"]["wrong_starts"] for v in subset),
                runs=len(subset),
                terminal_hits=sum(v["terminal_exact"] for v in subset),
                late_exact=sum(v["late_exact"] for v in subset) / len(subset),
                late_step=sum(v["late_step"] for v in subset) / len(subset),
            )
        )
    flags = []
    growing = [v for v in trials if v["cell"][1] == "grow"]
    hits = sum(v["terminal_exact"] for v in trials if v["cell"] in WIPED)
    discrepancies = []
    for g in groups:
        name = f"{g['track']} k={g['width']}"
        if g["material_disagreement"]:
            discrepancies.append(
                name
                + ": all-period and first-loss survival differ by at least 10 percentage points"
            )
        if (
            g["width"] == POOLS[g["track"]] + 1
            and g["terminal_survival"] < MIN_SURVIVAL
        ):
            flags.append(
                name
                + ": accuracy floor, survival below 20% cannot support the planning gap"
            )
    if hits <= 1:
        flags.append(
            "zero or one true-state terminal hit across eight wiped pilot runs"
        )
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
        growing=growing,
        terminal_hits=sum(v["terminal_exact"] for v in trials),
        wiped_terminal_hits=hits,
        terminal_planned=len(PILOT),
        review_flags=flags,
        disagreement_flags=discrepancies,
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
