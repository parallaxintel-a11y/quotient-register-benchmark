"""Operator-owned integration point, with no provider client or credential access."""

import re
import sqlite3
from contextlib import closing
from dataclasses import asdict
from hashlib import sha256
from pathlib import Path
from tempfile import mkdtemp

from budget import PERIODS
from conformance import verify
from ledger import BASE, DEMO
from runner import CAPS, EFFORT, MODEL, PROTOCOL, SMOKE, Guard, Reply, grid, record
from wire import encode

ROOT = Path(__file__).resolve().parent


def digest(value):
    return sha256(encode(value).encode()).hexdigest()


def protocol_lock(smoke, alphabet, model_id, parser_revision):
    """Record this commitment separately before collecting observations."""
    if (
        type(smoke) is not bool
        or not isinstance(model_id, str)
        or model_id in ("", "synthetic")
    ):
        raise ValueError("pin stage and returned model identifier")
    if type(parser_revision) is not str or not parser_revision.strip():
        raise ValueError("pin the independent parser revision")
    if alphabet.tokens & BASE.tokens or (not smoke and alphabet.tokens & DEMO.tokens):
        raise ValueError("official map must be disjoint from practice symbols")
    files = sorted([*ROOT.glob("*.py"), *ROOT.glob("*.md"), ROOT / "LICENSE"])
    footprint = {p.name: sha256(p.read_bytes()).hexdigest() for p in files}
    return dict(
        protocol=PROTOCOL,
        source=digest(footprint),
        smoke=smoke,
        vocabulary=digest(asdict(alphabet)),
        validator=parser_revision,
        model=MODEL,
        returned_model=model_id,
        effort=EFFORT,
        caps=dict(CAPS),
        cells=digest(SMOKE if smoke else grid()),
        periods=5 if smoke else PERIODS,
    )


class Pending(RuntimeError):
    """A call may already have been billed. Operator reconciliation is required."""


class Journal:
    """Single sequential owner. The SQLite database is private, separate from the logs."""

    def __init__(self, db, identity):
        self.db = db
        self.index = 0
        self.prepared = None
        self.backend = None
        db.execute("PRAGMA synchronous=FULL")
        with db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS meta (id INTEGER PRIMARY KEY, value TEXT NOT NULL)"
            )
            db.execute("""CREATE TABLE IF NOT EXISTS events(
                       n INTEGER PRIMARY KEY, fingerprint TEXT NOT NULL, bound INTEGER NOT NULL,
                       raw TEXT, inputs INTEGER, outputs INTEGER, model TEXT)""")
            db.execute("INSERT OR IGNORE INTO meta VALUES(1,?)", (encode(identity),))
            if db.execute("SELECT value FROM meta WHERE id=1").fetchone()[0] != encode(
                identity
            ):
                raise ValueError("protocol or budget differs from the existing journal")
        n, top, pending = db.execute(
            "SELECT count(*),coalesce(max(n),0),count(*)-count(raw) FROM events"
        ).fetchone()
        if pending:
            raise Pending("unresolved provider call, never retry it automatically")
        if n != top:
            raise ValueError("journal gap")
        self.prior = n

    def use(self, backend):
        self.backend = backend
        return self

    def input_bound(self, request):
        if self.prepared is not None:
            raise RuntimeError("overlapping requests")
        index = self.index + 1
        fp = digest(
            (
                request.prompt_sha256,
                request.phase,
                request.model,
                request.effort,
                request.cap,
            )
        )
        previous = None
        if index <= self.prior:
            row = self.db.execute(
                "SELECT fingerprint,bound,raw,inputs,outputs,model FROM events WHERE n=?",
                (index,),
            ).fetchone()
            if not row or row[0] != fp:
                raise ValueError("recorded prompt or request setting changed")
            bound = row[1]
            previous = Reply(*row[2:])
        else:
            bound = self.backend.input_bound(request)
        self.prepared = (index, request, fp, bound, previous)
        return bound

    def answer(self, request):
        n, expected, fp, bound, previous = self.prepared
        if expected is not request:
            raise ValueError("preflight mismatch")
        self.prepared = None
        self.index = n
        if previous is not None:
            return previous
        # Commit a unique reservation before dispatch. A second process cannot
        # insert the same ordinal, even if it opened the old journal concurrently.
        with self.db:
            self.db.execute(
                "INSERT INTO events(n,fingerprint,bound) VALUES(?,?,?)", (n, fp, bound)
            )
        reply = self.backend.answer(request)
        if (
            type(reply.raw) is not str
            or type(reply.model) is not str
            or type(reply.inputs) is not int
            or type(reply.outputs) is not int
        ):
            raise Pending(
                "bad response metadata, reconcile before any further requests"
            )
        with self.db:
            changed = self.db.execute(
                "UPDATE events SET raw=?,inputs=?,outputs=?,model=? WHERE n=? AND raw IS NULL",
                (reply.raw, reply.inputs, reply.outputs, reply.model, n),
            ).rowcount
            if changed != 1:
                raise Pending("reservation changed")
        return reply


def sponsor_run(
    folder,
    *,
    smoke,
    adapter_factory,
    parser,
    alphabet,
    model_id,
    parser_revision,
    expected_lock,
    limit=750,
    spent=0,
    approved_smoke=None,
):
    """A separate sponsor process must enforce authorization and a provider-side spend cap.

    'spent' is the amount already spent OUTSIDE this journal. Replay accounts for all prior
    replies from this journal once, against the same guard. Never fork an interrupted job.
    """
    lock = protocol_lock(smoke, alphabet, model_id, parser_revision)
    if digest(lock) != expected_lock:
        raise ValueError("lock mismatch")
    if not smoke and not (
        isinstance(approved_smoke, str) and re.fullmatch("[a-f0-9]{64}", approved_smoke)
    ):
        raise ValueError("sweep requires the sponsor-approved smoke digest")
    if not callable(adapter_factory) or parser is None:
        raise ValueError("missing transport or official validator")
    verify(parser)
    meter = Guard(limit, spent, model_id=model_id)
    root = Path(folder)
    root.mkdir(parents=True, exist_ok=True)
    destination = root / "complete"
    if destination.exists():
        raise FileExistsError("completed log already exists")
    identity = dict(
        lock=lock,
        approved_smoke=approved_smoke,
        limit=str(meter.limit),
        spent=str(meter.spent),
    )
    journal_file = root / "journal.sqlite"
    if not journal_file.exists() and any(root.iterdir()):
        raise ValueError("nonempty folder without journal")
    with closing(sqlite3.connect(journal_file)) as db:
        journal = Journal(db, identity)
        partial = Path(mkdtemp(prefix="attempt-", dir=root)) / "records"
        cells, n = (SMOKE, 5) if smoke else (grid(), PERIODS)
        report = record(
            partial,
            cells,
            n,
            lambda cell: journal.use(adapter_factory()),
            meter,
            alphabet,
            parser,
            "sponsor",
            False,
        )
        if journal.index < journal.prior or journal.index != report["model_calls"]:
            raise ValueError("unused journal calls")
        receipt = dict(
            protocol=lock,
            lock=expected_lock,
            approved_smoke=approved_smoke,
            usage=meter.used.summary(),
            spent_before=str(meter.spent),
            limit=str(meter.limit),
            log_sha256=report["log_sha256"],
        )
        (partial / "operator.json").write_text(encode(receipt) + "\n", encoding="utf8")
        partial.rename(destination)
    return receipt
