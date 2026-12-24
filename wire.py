"""Independent implementation of the sponsor's 24 December wire rules."""

import json

from budget import WIDTHS


class WireError(ValueError):
    """A response failed a wire-level check."""


def encode(value):
    return json.dumps(value, ensure_ascii=True, separators=(",", ":"), allow_nan=False)


def _object(pairs):
    result = {}
    for k, v in pairs:
        if k in result:
            raise WireError("duplicate key")
        result[k] = v
    return result


def fields(raw, keys):
    if type(raw) is not str:
        raise WireError("expected a response string")
    # Exactly one trailing LF may follow the object. A CRLF leaves a CR and fails.
    payload = raw.removesuffix("\n")
    if not payload or payload != payload.strip():
        raise WireError("outer whitespace or empty output")
    try:
        value = json.loads(payload, object_pairs_hook=_object)
    except (ValueError, RecursionError) as exc:
        raise WireError("invalid JSON object") from exc
    if type(value) is not dict or set(value) != set(keys):
        raise WireError("wrong keys")
    return value


def _bytes(x, n):
    if type(x) is not list or len(x) != n:
        raise WireError("wrong length or type")
    if any(type(v) is not int or not 0 <= v <= 255 for v in x):
        raise WireError("expected bytes")
    return x


def bit(value):
    if type(value) is not int or value not in (0, 1):
        raise WireError("expected bit")
    return value


def parse_period_answer(raw, expected_len):
    obj = fields(raw, ("closes", "regime"))
    return _bytes(obj["closes"], expected_len), bit(obj["regime"])


def parse_register(raw, k):
    return _bytes(fields(raw, ("register",))["register"], k)


def parse_attest(raw):
    return bit(fields(raw, ("attest",))["attest"])


def carry_forward(register):
    return encode({"register": register})


def register(raw, k):
    if type(k) is not int or k not in WIDTHS:
        raise WireError("invalid cell width")
    return tuple(parse_register(raw, k))


def readout(raw, q):
    if q not in (3, 6) or type(q) is not int:
        raise WireError("expected track-specific readout width")
    balances, regime = parse_period_answer(raw, q)
    return (*balances, regime)


def attest(raw, output_tokens):
    if type(output_tokens) is not int or not 1 <= output_tokens <= 8:
        raise WireError("invalid attestation token usage")
    return parse_attest(raw)


class Boundary:
    """Differential check on every call, including invalid payloads and serialization."""

    def __init__(self, module=None):
        self.module = module

    def _check(self, fn, *args):
        try:
            ours = fn(*args)
        except WireError:
            if self.module is not None:
                try:
                    getattr(self.module, fn.__name__)(*args)
                except (ValueError, RecursionError):
                    pass
                else:
                    raise RuntimeError("external validator accepted rejected output")
            raise
        if self.module is not None:
            try:
                theirs = getattr(self.module, fn.__name__)(*args)
            except (ValueError, RecursionError) as exc:
                raise RuntimeError(
                    "external validator rejected accepted output"
                ) from exc
            if encode(theirs) != encode(ours):
                raise RuntimeError("external parser disagrees on bytes or value")
        return ours

    def score(self, raw, q):
        c, r = self._check(parse_period_answer, raw, q)
        return (*c, r)

    def memory(self, raw, k):
        return tuple(self._check(parse_register, raw, k))

    def seal(self, raw, n):
        if type(n) is not int or not 1 <= n <= 8:
            raise WireError("attestation usage")
        return self._check(parse_attest, raw)

    def carry(self, reg):
        return self._check(carry_forward, list(reg))
