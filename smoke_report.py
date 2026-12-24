"""Summarize a verified five-period log. This module never dispatches a model call."""

import argparse
import json
from collections import defaultdict
from decimal import Decimal
from pathlib import Path

from budget import Usage, CACHE_MIN
from cache_sizing import combined_scenarios
from ledger import DEMO
from measure import SCENARIOS, load_counter, measure, practice_sizes
from replay import audit
from runner import CAPS
from wire import encode


def smoke_report(
    folder,
    digest,
    *,
    model,
    parser=None,
    practice=DEMO,
    sweep_alphabet=DEMO,
    counter=None,
):
    if not model or model == "synthetic":
        raise ValueError("test-double usage cannot calibrate a sponsor projection")
    counter = counter or load_counter()
    usage = Usage()
    ratios = []
    threshold_requests = []
    issues = []
    phase_usage = {name: Usage() for name in CAPS}
    padding = defaultdict(int)
    trials = []

    def observe(req, observed):
        usage.record(observed)
        phase_usage[req.phase].record(observed)
        if observed["input_tokens"] >= CACHE_MIN:
            threshold_requests.append(req.phase)
        if req.phase == "attest":
            if observed["finish_reason"] == "length":
                issues.append("truncated attestation")
            if observed["refusal"] or observed["finish_reason"] == "content_filter":
                issues.append("refused attestation")
        tokens = (
            12
            + counter(req.messages[0][1])
            + sum(4 + counter(t) for _, t in req.messages[1:])
        )
        ratios.append(observed["input_tokens"] / tokens)
        # Allow for response formatting beyond our compact simulated JSON.
        try:
            compact = counter(encode(json.loads(observed["raw"])))
        except (ValueError, RecursionError, TypeError):
            compact = 0
        padding[req.phase] = max(
            padding[req.phase], observed["output_tokens"] - compact
        )

    def collect(cell, rows, n):
        if n != 5:
            raise ValueError("expected the smoke test")
        attempts = [a for r in rows for a in r["attempts"]]
        trials.append(
            dict(
                cell=cell,
                planned=n,
                observed=len(rows),
                exact=sum(r["exact"] for r in rows),
                one_step=sum(r["one_step"]["correct"] for r in rows),
                first_step=sum(r["attempts"][0]["one_step"]["correct"] for r in rows),
                first_exact=sum(r["attempts"][0]["correct"] for r in rows),
                balances=sum(r["balances"] for r in rows),
                regime=sum(r["regime"] for r in rows),
                parser_failures=sum(a["syntax"] != "ok" for a in attempts),
                retries=len(attempts) - len(rows),
                last_valid=not rows[-1]["terminal"],
            )
        )

    verified = audit(
        folder,
        digest,
        parser=parser,
        alphabet=practice,
        model=model,
        collect=collect,
        observe=observe,
    )
    ratio = max(1, max(ratios))
    complete = all(t["observed"] == 5 and t["last_valid"] for t in trials)
    flags = list(dict.fromkeys(issues))
    if not complete:
        flags.append("incomplete practice trajectory")
    if any(not t["exact"] for t in trials):
        flags.append("at least one track has zero exact states")
    if any(not t["first_step"] for t in trials):
        flags.append(
            "at least one track has zero correct single transitions on first attempts"
        )
    if any(t["parser_failures"] for t in trials):
        flags.append("review invalid responses")
    if set(padding) != set(CAPS):
        flags.append("unobserved response phase")
    projection = pilot_projection = total = cached_total = None
    if complete and set(padding) == set(CAPS):
        projection = measure(
            counter, input_ratio=ratio, extra_output=padding, alphabet=sweep_alphabet
        )
        _, pilot_projection = practice_sizes(
            counter, input_ratio=ratio, extra_output=padding
        )
        total = {
            key: str(
                usage.cost
                + Decimal(pilot_projection[key]["standard_usd"])
                + Decimal(projection[key]["standard_usd"])
            )
            for key in SCENARIOS
        }
        cached_total = combined_scenarios(
            [pilot_projection["cache_scenarios"], projection["cache_scenarios"]],
            prior=usage.cost,
        )
        if any(Decimal(usd) > 750 for usd in total.values()):
            flags.append("one projected scenario breaches the combined ceiling")
    return dict(
        verification=verified,
        model=model,
        practice=trials,
        practice_usage=usage.summary(),
        by_phase={name: u.summary() for name, u in phase_usage.items()},
        cache_eligible_request_count=len(threshold_requests),
        measured_cached_input_share=usage.cached_tokens / usage.inputs,
        attestation_review_events=issues,
        combined_cache_sensitivity_usd=cached_total,
        cache_note="Measured smoke usage only. Sensitivities vary reusable-prefix hits and charge all eligible misses as writes. Never lock a seed count from smoke.",
        input_multiplier=ratio,
        extra_output_tokens=dict(padding),
        vocabulary="public practice proxy"
        if sweep_alphabet == DEMO
        else "supplied map",
        sweep_estimate=projection,
        pilot_estimate=pilot_projection,
        combined_standard_usd=total,
        review_flags=flags,
        action="Stop for sponsor review before the pilot. Review the pilot separately before a sweep.",
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(
        description="Estimate the cost of a sponsor sweep from verified smoke logs"
    )
    cli.add_argument("folder", type=Path)
    cli.add_argument("digest")
    cli.add_argument("model", help="exact returned model ID")
    cli.add_argument("output", type=Path)
    args = cli.parse_args()
    report = smoke_report(args.folder, args.digest, model=args.model)
    with args.output.open("x", encoding="utf-8", newline="\n") as output:
        output.write(json.dumps(report, indent=2) + "\n")
    print(report["action"])
