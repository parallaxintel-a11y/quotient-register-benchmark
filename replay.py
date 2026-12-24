"""Replay canonical JSONL. Rebuild every decision from recorded assistant strings."""

import argparse
import json
from collections import deque
from hashlib import sha256
from pathlib import Path

from budget import SEEDS, Usage
from stages import plan
from ledger import DEMO
from runner import PROTOCOL, CEILING, Reply, play
from wire import encode, fields


class Replay:
    def __init__(self, rows, model, observe=None):
        self.observe = observe
        self.queue = deque(
            c for row in rows for a in row["attempts"] for c in a["calls"]
        )
        self.model = model

    def input_bound(self, req):
        if not self.queue or self.queue[0]["phase"] != req.phase:
            raise ValueError("missing or reordered call")
        return self.queue[0]["input_tokens"]

    def answer(self, req):
        c = self.queue.popleft()
        if c["model"] != self.model:
            raise ValueError("unexpected model")
        if self.observe is not None:
            self.observe(req, c)
        return Reply(
            c["raw"],
            c["input_tokens"],
            c["output_tokens"],
            c["model"],
            c["cached_tokens"],
            c["cache_write_tokens"],
            c["finish_reason"],
            c["refusal"],
        )


class RecordedUsage:
    """The auditor never dispatches or reserves. Apply actual receipt charges in any order."""

    def __init__(self, model):
        self.model = model
        self.used = Usage()

    def call(self, source, req):
        bound = source.input_bound(req)
        reply = source.answer(req)
        reply.validate(bound, req.cap, self.model)
        reply.account(self.used)
        if self.used.cost > CEILING:
            raise ValueError("log usage exceeds the ceiling")
        return reply


def audit(
    folder,
    expected_digest,
    *,
    alphabet=DEMO,
    parser=None,
    model="synthetic",
    seed_count=SEEDS,
    collect=None,
    observe=None,
):
    """Pass an independently obtained digest. Discard all output on any exception."""
    folder = Path(folder)
    manifest = fields(
        (folder / "manifest.json").read_text(encoding="utf-8"),
        (
            "source",
            "stage",
            "protocol",
            "model_calls",
            "periods",
            "cells",
            "rows",
            "inject",
            "log_sha256",
            "test_double_calls",
        ),
    )
    stage = manifest["stage"]
    cells, periods = plan(stage, seed_count)
    smoke = stage == "smoke"
    synthetic = model == "synthetic"
    if type(model) is not str or not model:
        raise ValueError("pin a model identifier")
    digest = sha256()
    meter = RecordedUsage(model)
    rows = 0
    with (folder / "steps.jsonl").open("rb") as handle:
        for cell in cells:
            observations = []
            for _ in range(periods):
                line = handle.readline()
                if not line:
                    raise ValueError("incomplete trajectory")
                digest.update(line)
                row = json.loads(line)
                if line != (encode(row) + "\n").encode():
                    raise ValueError("noncanonical record")
                observations.append(row)
                rows += 1
                if row["terminal"]:
                    break
            source = Replay(observations, model, observe)
            rebuilt = play(
                cell, periods, source, meter, alphabet=alphabet, parser=parser
            )
            for t, (seen, derived) in enumerate(
                zip(observations, rebuilt, strict=True), 1
            ):
                if encode(seen) != encode(derived):
                    raise ValueError(f"record mismatch at {cell}, period {t}")
            if source.queue:
                raise ValueError("unexpected calls")
            if collect is not None:
                collect(cell, observations, periods)
        if handle.read(1):
            raise ValueError("extra records")
    if digest.hexdigest() != expected_digest:
        raise ValueError("log digest mismatch")
    required = dict(
        source="synthetic" if synthetic else "sponsor",
        protocol=PROTOCOL,
        stage=stage,
        model_calls=0 if synthetic else meter.used.calls,
        periods=periods,
        cells=cells,
        rows=rows,
        inject=smoke and synthetic,
        log_sha256=expected_digest,
        test_double_calls=meter.used.calls if synthetic else 0,
    )
    if json.dumps(manifest, sort_keys=True) != json.dumps(required, sort_keys=True):
        raise ValueError("inconsistent manifest or incomplete run")
    return {k: v for k, v in required.items() if k != "cells"}


if __name__ == "__main__":
    cli = argparse.ArgumentParser(
        description="Verify a local test log independently of its manifest"
    )
    cli.add_argument("folder", type=Path)
    cli.add_argument("digest")
    args = cli.parse_args()
    print(encode(audit(args.folder, args.digest)))
