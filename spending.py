"""One durable budget for all stages. Only short local transactions hold the mutex."""

import os
from contextlib import contextmanager
from dataclasses import astuple
from decimal import Decimal
from hashlib import sha256
from threading import Condition

from budget import Usage, reserve_price
from runner import CEILING, LimitError, Reply
from wire import encode


def digest(value):
    return sha256(encode(value).encode()).hexdigest()


def charge(inputs, outputs):
    usage = Usage()
    usage.add(inputs, outputs)
    return usage.cost


class Pending(RuntimeError):
    """The provider may have billed an unresolved call. No automatic reissue."""


@contextmanager
def controller(root):
    """One process per campaign. Workers share this process and its reservation ledger."""
    root.mkdir(parents=True, exist_ok=True)
    with (root / "owner.lock").open("a+b") as f:
        if os.name == "nt":
            import msvcrt

            if f.tell() == 0:
                f.write(b"0")
                f.flush()
            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield  # Closing the descriptor also releases Windows and POSIX locks.


class SharedBudget:
    """Use one SQLite connection in one controller, with one stream per trajectory."""

    def __init__(self, db, stage, identity, *, limit, spent, stage_limit):
        self.db, self.stage = db, stage
        self.condition = Condition()
        self.reserved = Decimal(0)
        self.stopped = False
        self.limit = Decimal(str(limit))
        self.spent = Decimal(str(spent))
        self.stage_limit = (
            Decimal(str(stage_limit)) if stage_limit is not None else self.limit
        )
        if not all(x.is_finite() for x in (self.limit, self.spent, self.stage_limit)):
            raise ValueError("nonfinite budget")
        if not (
            0 <= self.spent <= self.limit <= CEILING
            and 0 <= self.stage_limit <= self.limit
        ):
            raise ValueError("budget range")
        self.used = Usage()
        self.other = Usage()
        db.execute("PRAGMA synchronous=FULL")
        db.executescript("""
            CREATE TABLE IF NOT EXISTS config (id INTEGER PRIMARY KEY, value TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS stages (
                stage TEXT PRIMARY KEY, identity TEXT NOT NULL, sealed TEXT, evidence TEXT);
            CREATE TABLE IF NOT EXISTS events (
                stage TEXT, cell INTEGER, ordinal INTEGER, fp TEXT NOT NULL,
                bound INTEGER NOT NULL, cap INTEGER NOT NULL, raw TEXT,
                inputs INTEGER, outputs INTEGER, model TEXT,
                cached_tokens INTEGER, cache_write_tokens INTEGER, finish_reason TEXT,
                refusal TEXT, checksum TEXT,
                PRIMARY KEY(stage,cell,ordinal));
        """)
        config = encode([str(self.limit), str(self.spent), identity["campaign"]])
        stage_id = encode([identity, str(self.stage_limit)])
        with db:
            db.execute("INSERT OR IGNORE INTO config VALUES(1,?)", (config,))
            if (
                db.execute("SELECT value FROM config WHERE id=1").fetchone()[0]
                != config
            ):
                raise ValueError("campaign, model or budget changed")
            db.execute(
                "INSERT OR IGNORE INTO stages VALUES(?,?,NULL,NULL)", (stage, stage_id)
            )
            saved, sealed = db.execute(
                "SELECT identity,sealed FROM stages WHERE stage=?", (stage,)
            ).fetchone()
            if saved != stage_id:
                raise ValueError("stage identity changed")
            if sealed:
                raise FileExistsError("stage already completed")
        if db.execute("SELECT 1 FROM events WHERE checksum IS NULL LIMIT 1").fetchone():
            raise Pending("unresolved call in this campaign, reconcile before resuming")
        self.previous = {}
        self.by_stage = {}
        for (
            st,
            cell,
            ordinal,
            fp,
            bound,
            cap,
            raw,
            inp,
            out,
            model,
            cached,
            writes,
            reason,
            refusal,
            checksum,
        ) in db.execute(
            """SELECT stage,cell,ordinal,fp,bound,cap,raw,inputs,outputs,model,cached_tokens,cache_write_tokens,finish_reason,refusal,checksum
                   FROM events ORDER BY stage,cell,ordinal"""
        ):
            # Check the whole journal before any worker can dispatch. This
            # detects accidental corruption. It cannot authenticate a file.
            if checksum != digest(
                (
                    st,
                    cell,
                    ordinal,
                    fp,
                    bound,
                    cap,
                    raw,
                    inp,
                    out,
                    model,
                    cached,
                    writes,
                    reason,
                    refusal,
                )
            ):
                raise Pending(
                    "journal integrity failure, reconcile against provider receipts"
                )
            settled = Reply(raw, inp, out, model, cached, writes, reason, refusal)
            settled.validate(
                bound,
                cap,
                identity["campaign"]["returned_model"]
                if isinstance(identity["campaign"], dict)
                else None,
            )
            if st == stage:
                if ordinal != self.previous.get(cell, 0) + 1:
                    raise ValueError("journal gap")
                self.previous[cell] = ordinal
                settled.account(self.used)
            else:
                settled.account(self.other)
                settled.account(self.by_stage.setdefault(st, Usage()))
        if not self.room(Decimal(0)):
            raise LimitError("historical spend exceeds budget")
        self.replayed = 0
        self.max_reserved = Decimal(0)

    @property
    def charged(self):
        return self.spent + self.other.cost + self.used.cost

    def room(self, extra):
        return (
            self.charged + self.reserved + extra <= self.limit
            and self.used.cost + self.reserved + extra <= self.stage_limit
        )

    def quit(self):
        with self.condition:
            self.stopped = True
            self.condition.notify_all()

    def existing(self, cell, n, fp):
        with self.condition:
            if self.stopped:
                raise RuntimeError("campaign paused")
            if n > self.previous.get(cell, 0):
                return None
            row = self.db.execute(
                "SELECT fp,raw,inputs,outputs,model,cached_tokens,cache_write_tokens,finish_reason,refusal FROM events WHERE stage=? AND cell=? AND ordinal=?",
                (self.stage, cell, n),
            ).fetchone()
            if not row or row[0] != fp:
                raise ValueError("stored request mismatch")
            self.replayed += 1
            return Reply(*row[1:])

    def reserve(self, cell, n, fp, bound, cap):
        if type(bound) is not int or bound <= 0:
            raise ValueError("invalid local input bound")
        maximum = reserve_price(bound, cap)
        with self.condition:
            while not self.stopped and not self.room(maximum) and self.reserved:
                self.condition.wait()
            if self.stopped:
                raise RuntimeError("campaign paused")
            if not self.room(maximum):
                raise LimitError("insufficient shared balance before dispatch")
            with self.db:
                self.db.execute(
                    "INSERT INTO events(stage,cell,ordinal,fp,bound,cap) VALUES(?,?,?,?,?,?)",
                    (self.stage, cell, n, fp, bound, cap),
                )
            self.reserved += maximum
            self.max_reserved = max(self.max_reserved, self.reserved)
        return maximum

    def settle(self, cell, n, maximum, response):
        with self.condition:
            with self.db:
                row = self.db.execute(
                    "SELECT fp,bound,cap FROM events WHERE stage=? AND cell=? AND ordinal=? AND checksum IS NULL",
                    (self.stage, cell, n),
                ).fetchone()
                if row is None:
                    raise Pending("missing reservation")
                checksum = digest((self.stage, cell, n, *row, *astuple(response)))
                changed = self.db.execute(
                    """UPDATE events SET raw=?, inputs=?, outputs=?, model=?, cached_tokens=?, cache_write_tokens=?, finish_reason=?, refusal=?, checksum=?
                       WHERE stage=? AND cell=? AND ordinal=? AND checksum IS NULL""",
                    (*astuple(response), checksum, self.stage, cell, n),
                ).rowcount
                if changed != 1:
                    raise Pending("reservation changed")
            self.reserved -= maximum
            response.account(self.used)
            self.condition.notify_all()

    def seal(self, sha, evidence):
        with self.condition:
            if (
                self.stopped
                or self.reserved
                or self.replayed != sum(self.previous.values())
            ):
                raise Pending("unfinished, stopped or unreplayed events")
            with self.db:
                self.db.execute(
                    "UPDATE stages SET sealed=?, evidence=? WHERE stage=?",
                    (sha, evidence, self.stage),
                )


class StreamMeter:
    """A stream owns its ordering. All streams spend from one shared instance."""

    def __init__(self, shared, cell, model):
        self.shared, self.cell, self.model = shared, cell, model
        self.ordinal = 0

    def call(self, backend, request):
        self.ordinal += 1
        fp = digest(
            (
                request.prompt_sha256,
                request.phase,
                request.model,
                request.effort,
                request.cap,
            )
        )
        old = self.shared.existing(self.cell, self.ordinal, fp)
        if old is not None:
            return old
        bound = backend.input_bound(request)
        maximum = self.shared.reserve(self.cell, self.ordinal, fp, bound, request.cap)
        try:
            answer = backend.answer(request)
            if not isinstance(answer, Reply):
                raise Pending("invalid reply, inspect the provider receipt")
            try:
                answer.validate(bound, request.cap, self.model)
            except ValueError as exc:
                raise Pending("invalid receipt, reconcile provider usage") from exc
            self.shared.settle(self.cell, self.ordinal, maximum, answer)
            return answer
        except BaseException:
            self.shared.quit()
            raise
