"""Sponsor-operated, separate smoke, pilot and sweep. Nothing starts on import."""

import hashlib
import json
import re
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from dataclasses import asdict, dataclass
from pathlib import Path
from tempfile import mkdtemp

from budget import SEEDS, Usage
from conformance import verify
from runner import CAPS, EFFORT, MODEL, play
from spending import Pending, SharedBudget, StreamMeter, controller, digest
from stages import PROTOCOL, plan, CANDIDATES
from transfer import check_stage_maps
from wire import encode

ROOT = Path(__file__).resolve().parent


# Keep the task, transport, parser boundary, replay and price code invariant.
# No post-pilot analysis file may be imported by this execution path.
FIXED = (
    "budget.py",
    "chat_transport.py",
    "conformance.py",
    "gate.py",
    "ledger.py",
    "replay.py",
    "runner.py",
    "spending.py",
    "sponsor.py",
    "stages.py",
    "transfer.py",
    "wire.py",
    "DESIGN.md",
    "LICENSE",
)
REPORTS = {
    "smoke": ("smoke_report.py", "measure.py", "cache_sizing.py"),
    "pilot": (
        "pilot_report.py",
        "decision.py",
        "absorbing.py",
        "power.py",
        "h3.py",
        "measure.py",
        "cache_sizing.py",
        "DECISION.md",
    ),
    "sweep": (
        "ANALYSIS.md",
        "analyze.py",
        "h3.py",
        "summarize.py",
        "power.py",
        "absorbing.py",
    ),
}


def footprint(files):
    return digest(
        {n: hashlib.sha256((ROOT / n).read_bytes()).hexdigest() for n in sorted(files)}
    )


@dataclass(frozen=True)
class SweepPlan:
    """Record a separately authorized plan after review of the two practice logs."""

    seed_count: int
    registration_sha256: str
    smoke_sha256: str
    pilot_sha256: str

    def __post_init__(self):
        if type(self.seed_count) is not int or self.seed_count not in CANDIDATES:
            raise ValueError("unsupported count")
        for key in (self.registration_sha256, self.smoke_sha256, self.pilot_sha256):
            if not isinstance(key, str) or not re.fullmatch("[a-f0-9]{64}", key):
                raise ValueError("need a plan and two log digests")


def protocol_lock(stage, alphabet, model_id, parser_revision, *, sweep_plan=None):
    """Record each digest independently before seeing any data from that stage."""
    if stage == "sweep":
        if not isinstance(sweep_plan, SweepPlan):
            raise ValueError("sweep requires a separately reviewed post-pilot plan")
    elif sweep_plan is not None:
        raise ValueError("no H3 commitment during smoke or pilot")
    cells, periods = plan(stage, sweep_plan.seed_count if sweep_plan else SEEDS)
    if (
        type(model_id) is not str
        or not model_id.strip()
        or model_id == "synthetic"
        or type(parser_revision) is not str
        or not parser_revision.strip()
    ):
        raise ValueError("pin returned model ID and reference parser revision")
    check_stage_maps(stage, alphabet)
    return dict(
        protocol=PROTOCOL,
        source=footprint(FIXED),
        report_source=footprint(REPORTS[stage]),
        sweep_plan=asdict(sweep_plan) if sweep_plan else None,
        stage=stage,
        vocabulary=digest(asdict(alphabet)),
        validator=parser_revision,
        model=MODEL,
        returned_model=model_id,
        effort=EFFORT,
        caps=dict(CAPS),
        cells=digest(cells),
        periods=periods,
    )


def evidence_commitment(folder, steps_sha):
    """Bind the sealed log, manifest and exact operator receipt to the campaign."""
    return digest(
        (
            steps_sha,
            *(
                hashlib.sha256((folder / name).read_bytes()).hexdigest()
                for name in ("operator.json", "manifest.json")
            ),
        )
    )


def approvals(root, db, stage, smoke, pilot):
    # An operator must independently authorize each stage. Log identity alone
    # cannot convey that authorization. Recheck both sealed predecessors.
    summaries = {}
    for prior, expected, required in (
        ("smoke", smoke, stage != "smoke"),
        ("pilot", pilot, stage == "sweep"),
    ):
        if not required:
            if expected is not None:
                raise ValueError("unexpected approval digest")
            continue
        steps = root / prior / "complete" / "steps.jsonl"
        if not expected or not steps.is_file():
            raise ValueError(f"missing approved {prior} result")
        sealed = db.execute(
            "SELECT sealed,evidence FROM stages WHERE stage=?", (prior,)
        ).fetchone()
        with steps.open("rb") as f:
            recorded = hashlib.file_digest(f, "sha256").hexdigest()
        if (
            not sealed
            or sealed[0] != expected
            or recorded != expected
            or sealed[1] != evidence_commitment(steps.parent, recorded)
        ):
            raise ValueError(f"unverified {prior} log")
        summaries[prior] = json.loads(
            (steps.parent / "operator.json").read_text(encoding="utf8")
        )["usage"]
    return summaries


def dispatch(
    folder, cells, periods, workers, adapter_factory, budget, model_id, alphabet, parser
):
    """Stream a trajectory per worker. Combine private shards in protocol order."""
    work = Path(mkdtemp(prefix="attempt-", dir=folder))
    records = work / "records"
    records.mkdir()

    def trajectory(index):
        try:
            meter = StreamMeter(budget, index, model_id)
            # Each factory invocation must return an independent stateless transport.
            backend = adapter_factory()
            shard = work / f"{index}.jsonl"
            with shard.open("xb") as f:
                for row in play(
                    cells[index],
                    periods,
                    backend,
                    meter,
                    alphabet=alphabet,
                    parser=parser,
                ):
                    f.write((encode(row) + "\n").encode())
            return shard
        except BaseException:
            budget.quit()
            raise

    log = hashlib.sha256()
    count = 0
    with (
        ThreadPoolExecutor(max_workers=workers) as pool,
        (records / "steps.jsonl").open("xb") as dest,
    ):
        try:
            for shard in pool.map(trajectory, range(len(cells))):
                with shard.open("rb") as stream:
                    for line in stream:
                        count += 1
                        log.update(line)
                        dest.write(line)
                shard.unlink()  # A private fragment generated by this invocation only.
        except BaseException:
            budget.quit()
            raise
    return records, count, log.hexdigest()


def sponsor_run(
    folder,
    *,
    stage,
    adapter_factory,
    parser,
    alphabet,
    model_id,
    parser_revision,
    expected_lock,
    limit=750,
    spent=0,
    stage_limit=None,
    approved_smoke=None,
    approved_pilot=None,
    workers=1,
    sweep_plan=None,
):
    """One local campaign folder and one cost ledger. Never dispatch the successor stage.

    'spent' covers charges outside the entire campaign. Each stage is a separate
    sponsor decision. 'workers' only parallelizes independent trajectories.
    """
    lock = protocol_lock(
        stage, alphabet, model_id, parser_revision, sweep_plan=sweep_plan
    )
    if sweep_plan and (
        sweep_plan.smoke_sha256 != approved_smoke
        or sweep_plan.pilot_sha256 != approved_pilot
    ):
        raise ValueError("reviewed predecessor hashes differ from the sweep commitment")
    if digest(lock) != expected_lock:
        raise ValueError("lock mismatch")
    if not callable(adapter_factory) or parser is None:
        raise ValueError("missing transport or official validator")
    if type(workers) is not int or workers < 1:
        raise ValueError("expected positive worker count")
    verify(parser)
    cells, periods = plan(stage, sweep_plan.seed_count if sweep_plan else SEEDS)
    root = Path(folder).resolve()
    if ROOT == root or ROOT in root.parents:
        raise ValueError("keep private campaign data outside the repository")
    job = root / stage
    destination = job / "complete"
    campaign = {
        k: lock[k]
        for k in (
            "protocol",
            "source",
            "validator",
            "model",
            "returned_model",
            "effort",
            "caps",
        )
    }
    identity = dict(
        campaign=campaign,
        lock=lock,
        approved_smoke=approved_smoke,
        approved_pilot=approved_pilot,
    )
    with controller(root):
        if destination.exists():
            raise FileExistsError("completed stage already exists")
        journal = root / "journal.sqlite"
        if not journal.exists() and (
            stage != "smoke" or any(p.name != "owner.lock" for p in root.iterdir())
        ):
            raise ValueError("need an empty smoke folder or existing campaign")
        with closing(sqlite3.connect(journal, check_same_thread=False)) as db:
            prior = approvals(root, db, stage, approved_smoke, approved_pilot)
            budget = SharedBudget(
                db, stage, identity, limit=limit, spent=spent, stage_limit=stage_limit
            )
            for prior_stage, usage in prior.items():
                if budget.by_stage.get(prior_stage, Usage()).summary() != usage:
                    raise Pending(
                        "sealed spending differs from journal, reconcile before continuing"
                    )
            job.mkdir(exist_ok=True)
            records, rows, sha = dispatch(
                job,
                cells,
                periods,
                min(workers, len(cells)),
                adapter_factory,
                budget,
                model_id,
                alphabet,
                parser,
            )
            manifest = dict(
                source="sponsor",
                protocol=PROTOCOL,
                stage=stage,
                model_calls=budget.used.calls,
                periods=periods,
                cells=cells,
                rows=rows,
                inject=False,
                log_sha256=sha,
                test_double_calls=0,
            )
            receipt = dict(
                protocol=lock,
                lock=expected_lock,
                approved_smoke=approved_smoke,
                approved_pilot=approved_pilot,
                usage=budget.used.summary(),
                prior_stage_usage=budget.other.summary(),
                spent_before=str(budget.spent),
                limit=str(budget.limit),
                stage_limit=str(budget.stage_limit),
                campaign_usd=str(budget.charged),
                log_sha256=sha,
            )
            for name, item in (("manifest", manifest), ("operator", receipt)):
                (records / (name + ".json")).write_text(
                    encode(item) + "\n", encoding="utf8", newline="\n"
                )
            if (
                budget.stopped
                or budget.reserved
                or budget.replayed != sum(budget.previous.values())
            ):
                raise Pending("incomplete ledger")
            # A crash between rename and seal leaves immutable evidence for manual
            # reconciliation. Neither a rerun nor the next stage is authorized.
            records.rename(destination)
            budget.seal(sha, evidence_commitment(destination, sha))
        return receipt
