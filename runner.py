"""Offline runner and an injection point for a sponsor-owned adapter. No HTTP client."""

import argparse
from dataclasses import dataclass
from decimal import Decimal
from hashlib import sha256
from pathlib import Path

from budget import CELLS, Usage, reserve_price
from stages import PROTOCOL, SMOKE as SMOKE, grid as grid, identify, plan
from transfer import schedule
from gate import passes
from ledger import (
    BASE,
    DEMO,
    POOLS,
    document,
    encode_state,
    mock_answer,
    system_text,
    update,
)
from wire import Boundary, WireError, encode

MODEL = "gpt-6-luna"
EFFORT = "none"
CEILING = Decimal("750.00")
CAPS = {"score": 48, "memory": 96, "attest": 8}
MEMORY = "Return the register."
ATTEST = "Re-read this step. Attest 1 if correct, else 0."
RETRY = "Check failed. Retry this period once. Report closes."


@dataclass(frozen=True)
class Request:
    phase: str
    messages: tuple
    cap: int
    model: str = MODEL
    effort: str = EFFORT
    prompt_sha256: str = ""


@dataclass(frozen=True)
class Reply:
    raw: str | None
    inputs: int
    outputs: int
    model: str = MODEL
    cached_tokens: int = 0
    cache_write_tokens: int = 0
    finish_reason: str = "stop"
    refusal: str | None = None

    @property
    def failure(self):
        if self.finish_reason == "length":
            return "length"
        if self.refusal or self.finish_reason == "content_filter":
            return "refusal"
        return None

    def validate(self, bound, cap, model):
        if (
            type(self.inputs) is not int
            or not 0 < self.inputs <= bound
            or type(self.outputs) is not int
            or not 0 <= self.outputs <= cap
            or self.finish_reason not in ("stop", "length", "content_filter")
            or (self.refusal is not None and type(self.refusal) is not str)
            or (self.raw is not None and type(self.raw) is not str)
            or (not self.failure and (self.raw is None or self.outputs == 0))
            or type(self.model) is not str
            or not self.model
            or model is not None
            and self.model != model
        ):
            raise ValueError("unexpected reply, model or provider usage")
        actual = Usage()
        self.account(actual)
        if actual.cost > reserve_price(bound, cap):
            raise ValueError("unexplained charge above reservation")

    def account(self, usage):
        usage.add(
            self.inputs,
            self.outputs,
            cached_tokens=self.cached_tokens,
            cache_write_tokens=self.cache_write_tokens,
        )


class LimitError(RuntimeError):
    pass


class Guard:
    """One shared, sequential meter. A live provider must separately enforce its own hard cap."""

    def __init__(self, limit=CEILING, spent=0, *, model_id=None):
        self.model_id = model_id
        self.limit = Decimal(str(limit))
        self.spent = Decimal(str(spent))
        if not 0 <= self.spent <= self.limit <= CEILING:
            raise ValueError("budget range")
        self.used = Usage()
        self.stopped = False

    def call(self, backend, request):
        if self.stopped:
            raise LimitError("meter stopped")
        bound = backend.input_bound(request)
        if type(bound) is not int or bound <= 0:
            raise ValueError("missing conservative input count")
        if self.spent + self.used.cost + reserve_price(bound, request.cap) > self.limit:
            self.stopped = True
            raise LimitError("budget exhausted before dispatch")
        self.stopped = True
        answer = backend.answer(request)
        try:
            answer.validate(bound, request.cap, self.model_id)
        except (ValueError, AttributeError) as exc:
            raise LimitError("invalid reply") from exc
        answer.account(self.used)
        self.stopped = False
        return answer


class Local:
    """Deterministic format test. The score function sees only the visible document."""

    def __init__(self, cell, inject=False):
        self.track, _, _, self.k, _ = cell
        self.inject = inject
        self.once = False
        self.state = None

    def input_bound(self, req):
        # Unit counts for plumbing tests only. See measure.py for sizing estimates.
        return 1

    def answer(self, req):
        if req.phase == "score":
            text = next(
                v
                for role, v in reversed(req.messages)
                if role == "user" and v.startswith('{"register":')
            )
            answer = mock_answer(text, self.track, self.k)
            self.state = (*answer["closes"], answer["regime"])
            if self.inject and not self.once:
                self.once = True
                answer["closes"][0] = (answer["closes"][0] + 1) % 256
        elif req.phase == "memory":
            answer = {"register": encode_state(self.state, self.k)}
        else:
            answer = {"attest": 1}
        return Reply(encode(answer), 1, 1, "synthetic")


class Dialogue:
    def __init__(self, system, backend, meter):
        self.system = system
        self.backend = backend
        self.meter = meter
        self.reset()
        self.events = []

    def append(self, role, text):
        self.messages.append((role, text))
        self.digest.update((encode((role, text)) + "\n").encode())

    def reset(self):
        self.messages = []
        self.digest = sha256()
        self.append("system", self.system)

    def ask(self, phase, prompt):
        self.append("user", prompt)
        request = Request(
            phase,
            tuple(self.messages),
            CAPS[phase],
            prompt_sha256=self.digest.hexdigest(),
        )
        result = self.meter.call(self.backend, request)
        self.events.append(
            dict(
                phase=phase,
                prompt_sha256=self.digest.hexdigest(),
                raw=result.raw,
                model=result.model,
                input_tokens=result.inputs,
                output_tokens=result.outputs,
                cached_tokens=result.cached_tokens,
                cache_write_tokens=result.cache_write_tokens,
                finish_reason=result.finish_reason,
                refusal=result.refusal,
            )
        )
        # Preserve the exact partial content and any refusal in the log.
        # Only visible text returns to the conversation. No oracle hints.
        self.append("assistant", result.raw or result.refusal or "")
        if result.failure:
            raise WireError("billed model failure")
        return result


def interact(dialog, q, k, gate, carry, visible, boundary):
    """Extract the final pair without a reference state, seed or look-ahead."""
    attempts = []
    prompt = boundary.carry(carry) + "\n" + visible + "\nReport closes."
    for attempt in range(2 if gate == "hard" else 1):
        dialog.events = []
        predicted = reg = attestation = None
        syntax = "score"
        try:
            response = dialog.ask("score", prompt if not attempt else RETRY)
            predicted = boundary.score(response.raw, q)
            syntax = "memory"
            answer = dialog.ask("memory", MEMORY)
            reg = boundary.memory(answer.raw, k)
            if gate == "soft":
                syntax = "attest"
                receipt = dialog.ask("attest", ATTEST)
                attestation = boundary.seal(receipt.raw, receipt.outputs)
            syntax = "ok"
        except WireError:
            pass
        passed = passes(carry, visible, predicted, reg) if gate == "hard" else None
        attempts.append(
            dict(
                syntax=syntax,
                gate_ok=passed,
                attest=attestation,
                calls=dialog.events,
                predicted=predicted,
            )
        )
        if gate == "soft" or passed:
            break
    return reg, attempts


def grade(prediction, truth):
    """Silent scores. Neither the gate nor the adapter receives these fields."""
    balances = prediction is not None and prediction[:-1] == truth[:-1]
    regime = prediction is not None and prediction[-1] == truth[-1]
    return dict(balances=balances, regime=regime, correct=balances and regime)


def play(cell, periods, backend, meter, *, alphabet=DEMO, parser=None):
    """The only cross-period input under a wipe is the canonical register."""
    track, memory, gate, k, seed = cell
    if (
        (track, memory, gate, k) not in CELLS
        or type(k) is not int
        or type(seed) is not int
        or type(periods) is not int
        or periods < 1
    ):
        raise ValueError("unknown cell")
    alphabets = schedule(periods, alphabet)
    boundary = Boundary(parser)
    q = POOLS[track]
    state = (0,) * (q + 1)
    carry = (0,) * k
    dialog = Dialogue(system_text(track, k, gate), backend, meter)
    survived = True
    for step in range(1, periods + 1):
        if memory == "wipe":
            dialog.reset()
        doc = document(seed, step - 1, track)
        alpha = alphabets[step - 1]
        visible = doc.render(alpha)
        reg, attempts = interact(dialog, q, k, gate, carry, visible, boundary)
        # Scoring begins strictly after all branch decisions, even under a retry.
        state = update(state, doc, track)
        # A separate silent counterfactual. Always use this period's incoming
        # carry, including on a retry. Ignore any optional spare bytes.
        local_truth = None
        if k >= q + 1:
            incoming = (*carry[1 : q + 1], carry[0] % 2)
            local_truth = update(incoming, doc, track)
        for attempt in attempts:
            attempt.update(grade(attempt["predicted"], state))
            attempt["one_step"] = (
                grade(attempt["predicted"], local_truth)
                if local_truth is not None
                else None
            )
        final = attempts[-1]
        survived = survived and final["correct"] and final["syntax"] == "ok"
        yield dict(
            cell=cell,
            t=step,
            transfer=alpha is not BASE,
            document=visible,
            start=carry,
            truth=state,
            register=reg,
            attempts=attempts,
            exact=final["correct"],
            one_step=final["one_step"],
            balances=final["balances"],
            regime=final["regime"],
            alive=survived,
            terminal=reg is None,
        )
        if reg is None:
            return
        carry = reg


def write_run(folder, cells, periods, *, inject=False):
    """Deterministic local data for replay and regression tests."""
    return record(
        folder,
        cells,
        periods,
        lambda c: Local(c, inject and c[2] == "hard"),
        Guard(model_id="synthetic"),
        DEMO,
        None,
        "synthetic",
        inject,
    )


def record(folder, cells, periods, create, meter, alphabet, parser, source, inject):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=False)
    starting = meter.used.calls
    root = sha256()
    count = 0
    with (folder / "steps.jsonl").open("xb") as log:
        for cell in cells:
            backend = create(cell)
            for row in play(
                cell, periods, backend, meter, alphabet=alphabet, parser=parser
            ):
                line = (encode(row) + "\n").encode()
                root.update(line)
                log.write(line)
                count += 1
    calls = meter.used.calls - starting
    report = dict(
        source=source,
        protocol=PROTOCOL,
        stage=identify(cells, periods),
        model_calls=calls if source == "sponsor" else 0,
        periods=periods,
        cells=cells,
        rows=count,
        inject=inject,
        log_sha256=root.hexdigest(),
        test_double_calls=calls if source == "synthetic" else 0,
    )
    (folder / "manifest.json").write_text(
        encode(report) + "\n", encoding="utf-8", newline="\n"
    )
    return report


def main():
    cli = argparse.ArgumentParser(
        description="Generate a practice log using a local deterministic responder."
    )
    cli.add_argument("mode", choices=["smoke", "pilot", "grid"])
    cli.add_argument("destination", type=Path)
    args = cli.parse_args()
    cells, periods = plan("sweep" if args.mode == "grid" else args.mode)
    report = write_run(args.destination, cells, periods, inject=args.mode == "smoke")
    print(encode({k: v for k, v in report.items() if k != "cells"}))


if __name__ == "__main__":
    main()
