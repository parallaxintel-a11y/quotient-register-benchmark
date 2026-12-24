"""Review-only pilot sizing. No network calls, approval, dispatch or plan creation."""

from collections import defaultdict
from decimal import Decimal
from functools import lru_cache
from pathlib import Path
import json

from absorbing import detections, first_loss_hits, REPS, profile, GAPS
from budget import Usage
from ledger import DEMO, POOLS
from measure import load_counter, measure
from pilot_report import pilot_report, estimates, MIN_SURVIVAL
from replay import audit
from runner import CAPS, CEILING
from stages import CANDIDATES
from wire import encode, fields

POWER_TARGET = 0.80
GAP = MIN_SURVIVAL
SIMULATION_SEED = 24122629
RESERVE_FACTOR = Decimal("1.20")
DISCOUNT = Decimal("0.05")


def read_fraction(growing):
    """Limit credit to the worse of the two measured token shares less 5 points."""
    if len(growing) != 2 or {tuple(x["cell"]) for x in growing} != {
        ("A", "grow", "hard", 4, 201),
        ("B", "grow", "hard", 7, 201),
    }:
        raise ValueError("need both growing trajectories")
    values = []
    for item in growing:
        u = item["usage"]
        if not u or not 0 <= u["cached_tokens"] <= u["inputs"] or not u["inputs"]:
            raise ValueError("invalid cache observations")
        values.append(Decimal(u["cached_tokens"]) / Decimal(u["inputs"]))
    return max(Decimal(0), min(values) - DISCOUNT)


def anchor_pairs(groups):
    """Use every reached outgoing register. Preserve the independent k=24 data."""
    observed = {(r["track"], r["width"]): r for r in groups}
    if len(groups) != 4 or set(observed) != {
        (t, k) for t, q in POOLS.items() for k in (q + 1, 24)
    }:
        raise ValueError("four wiped groups required")

    def rate(t, k):
        r = observed[t, k]
        if r["runs"] != 2 or r["memory"] != "wipe":
            raise ValueError("two wiped trajectories required")
        row = estimates(
            r["transition_errors"],
            r["reached"],
            r["first_losses"],
            r["periods_at_risk"],
        )
        return row["terminal_survival"]

    return tuple(rate(t, POOLS[t] + 1) for t in "AB"), tuple(rate(t, 24) for t in "AB")


def planning_power(groups, n=REPS):
    if type(n) is not int or n <= 0:
        raise ValueError("positive replication count required")
    peaks, wide = anchor_pairs(groups)
    if min(peaks) < GAP:
        raise ValueError("accuracy floor, cannot assume the 20-point gap")
    by_gap = {}
    for gap in GAPS:
        if gap > min(peaks):
            result = dict(feasible=False, reason="gap exceeds estimated survival at d")
        else:
            result = experiment(profile(peaks, gap, wide), n)
        by_gap[str(round(gap * 100))] = result
    return dict(seed=SIMULATION_SEED, trials=n, planning_gap_pp=20, by_gap_pp=by_gap)


def experiment(p, n):
    import numpy as np

    rng = np.random.default_rng(SIMULATION_SEED)
    totals = {k: np.zeros(2, dtype=int) for k in CANDIDATES}
    for start in range(0, n, 100):
        size = min(100, n - start)
        u = rng.uniform(-0.08, 0.08, size=(size, 1, 1, 1, max(CANDIDATES)))
        q = p[None, ..., None]
        conditional = q + u * (2 * np.minimum(q, 1 - q))
        hits = first_loss_hits(conditional, rng.random(conditional.shape))
        for k in CANDIDATES:
            totals[k] += detections(hits[..., :k])
    return dict(
        feasible=True,
        assumed_terminal_rates=p.tolist(),
        estimates={
            str(k): dict(
                location=int(loc), joint=int(joint), joint_power=int(joint) / n
            )
            for k, (loc, joint) in totals.items()
        },
    )


def choose(rows, *, spent, limit, hold=False):
    """A proposal only. No automatic step follows the pilot."""
    if not (0 <= spent <= limit <= CEILING) or set(rows) != set(CANDIDATES):
        raise ValueError("invalid cost envelope or missing candidate")
    evaluated = {}
    feasible = []
    passing = []
    for n in CANDIDATES:
        stress = Decimal(rows[n]["retry_usd"])
        power = rows[n]["joint_power"]
        if not stress.is_finite() or stress <= 0 or not 0 <= power <= 1:
            raise ValueError("invalid cost or power")
        required = spent + RESERVE_FACTOR * stress
        fits = required <= limit
        evaluated[str(n)] = dict(
            rows[n], with_margin_and_prior_usd=str(required), affordable=fits
        )
        if fits:
            feasible.append(n)
            if power >= POWER_TARGET:
                passing.append(n)
    decision = (
        "hold for floor or incomplete pilot"
        if hold
        else (
            "no size fits"
            if not feasible
            else ("propose for review" if passing else "power shortfall")
        )
    )
    return dict(
        candidates=evaluated,
        status=decision,
        proposal=None if hold or not passing else min(passing),
        largest_affordable_for_discussion=max(feasible) if feasible else None,
        approval_granted=False,
    )


def reviewed_stage(folder, sha, model, parser, counter, ratios, padding):
    """Replay the independently identified log. Keep raw records out of the decision."""
    usage = Usage()

    def observe(req, call):
        usage.record(call)
        proxy = (
            12
            + counter(req.messages[0][1])
            + sum(4 + counter(x) for _, x in req.messages[1:])
        )
        ratios.append(call["input_tokens"] / proxy)
        try:
            compact = counter(encode(json.loads(call["raw"])))
        except (TypeError, ValueError, RecursionError):
            compact = 0
        padding[req.phase] = max(padding[req.phase], call["output_tokens"] - compact)

    result = audit(folder, sha, parser=parser, model=model, observe=observe)
    receipt = fields(
        (Path(folder) / "operator.json").read_text(encoding="utf8"),
        (
            "protocol",
            "lock",
            "approved_smoke",
            "approved_pilot",
            "usage",
            "prior_stage_usage",
            "spent_before",
            "limit",
            "stage_limit",
            "campaign_usd",
            "log_sha256",
        ),
    )
    if (
        receipt["log_sha256"] != sha
        or receipt["usage"] != usage.summary()
        or result["stage"] != receipt["protocol"]["stage"]
    ):
        raise ValueError("mismatched receipt")
    return receipt


def review(
    smoke_folder,
    smoke_sha,
    pilot_folder,
    pilot_sha,
    *,
    model,
    parser,
    smoke_lock,
    pilot_lock,
    sweep_alphabet=DEMO,
    counter=None,
):
    """Call after sponsor review with externally supplied limits and approved digests."""
    from sponsor import digest, protocol_lock
    from transfer import PRACTICE

    if not model or model == "synthetic" or parser is None:
        raise ValueError("sponsor logs and validator required")
    counter = lru_cache(maxsize=65536)(counter or load_counter())
    ratios = []
    padding = defaultdict(int)
    smoke = reviewed_stage(
        smoke_folder, smoke_sha, model, parser, counter, ratios, padding
    )
    pilot = reviewed_stage(
        pilot_folder, pilot_sha, model, parser, counter, ratios, padding
    )
    rev = smoke["protocol"]["validator"]
    for rec, stage, alpha, lock in (
        (smoke, "smoke", DEMO, smoke_lock),
        (pilot, "pilot", PRACTICE, pilot_lock),
    ):
        intended = protocol_lock(stage, alpha, model, rev)
        if (
            rec["protocol"] != intended
            or rec["lock"] != lock
            or digest(intended) != lock
            or rec["approved_pilot"] is not None
        ):
            raise ValueError("stage commitments differ")
        if Decimal(rec["usage"]["standard_usd"]) > Decimal(rec["stage_limit"]):
            raise ValueError("stage cap exceeded")
    if (
        smoke["approved_smoke"] is not None
        or pilot["approved_smoke"] != smoke_sha
        or smoke["prior_stage_usage"] != Usage().summary()
        or pilot["prior_stage_usage"] != smoke["usage"]
        or any(smoke[k] != pilot[k] for k in ("spent_before", "limit"))
    ):
        raise ValueError("inconsistent campaign history")
    prior = Decimal(smoke["spent_before"])
    limit = Decimal(pilot["limit"])
    if not 0 <= prior <= limit <= CEILING:
        raise ValueError("invalid prior spend")
    for receipt in (smoke, pilot):
        prior += Decimal(receipt["usage"]["standard_usd"])
        if prior != Decimal(receipt["campaign_usd"]) or not prior <= limit:
            raise ValueError("unreconciled campaign usage")
    audited = pilot_report(pilot_folder, pilot_sha, model=model, parser=parser)
    hold = bool(audited["review_flags"] or set(padding) != set(CAPS))
    report = dict(
        source_logs=[smoke_sha, pilot_sha],
        pilot=audited,
        model=model,
        prior_spend_usd=str(prior),
        limit_usd=str(limit),
        approval_granted=False,
        vocabulary="practice proxy" if sweep_alphabet == DEMO else "sponsor bank",
        max_input_multiplier=max([1] + ratios),
        output_padding=dict(padding),
    )
    if hold:
        return dict(
            report,
            status="hold for floor, syntax, missing phase or incomplete pilot",
            proposal=None,
        )
    share = read_fraction(audited["growing"])
    power = planning_power(audited["groups"])
    rows = {}
    for k in CANDIDATES:
        sample = measure(
            counter,
            seeds=tuple(range(k)),
            alphabet=sweep_alphabet,
            input_ratio=report["max_input_multiplier"],
            extra_output=padding,
            planning_share=share,
        )
        plan = sample["pilot_based"]
        rows[k] = dict(
            no_retry_usd=plan["no_retry"]["standard_usd"],
            retry_usd=plan["every_hard_period_retried"]["standard_usd"],
            joint_power=power["by_gap_pp"]["20"]["estimates"][str(k)]["joint_power"],
            token_breakdown=plan,
        )
    return dict(
        report,
        planning_read_share=str(share),
        power_sensitivity=power,
        recommendation=choose(rows, spent=prior, limit=limit),
    )
