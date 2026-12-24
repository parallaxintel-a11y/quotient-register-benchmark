"""Bidirectional wire contract tests, run with a supplied parser or the local implementation."""

from collections import Counter

import wire
from budget import WIDTHS


def examples():
    tests = []

    def add(name, args, out=None):
        tests.append((name, args, out))

    def formats(name, obj, suffix, out):
        base = wire.encode(obj)
        for raw in (base, base + "\n", base.replace(":", ": ").replace(",", ", ")):
            add(name, (raw, *suffix), out)
        for raw in (
            "",
            "[]",
            "null",
            " " + base,
            base + " ",
            base + "\r\n",
            base + "\n\n",
            base + "\t",
            base + base,
            "\ufeff" + base,
            "\u2007" + base,
            "```json\n" + base + "\n```",
            base[:-1] + ',"extra":1}',
            base[:-1] + ",",
            "{" + base[1:-1] + "," + base[1:],
            '{"nested":' + base + "}",
            base[:-2],
        ):
            add(name, (raw, *suffix))

    invalid = [
        "-1",
        "256",
        "true",
        "false",
        "null",
        '"9"',
        '"1,2"',
        "[0]",
        "{}",
        "1.0",
        "1e0",
        "NaN",
        "Infinity",
        "-Infinity",
        "0x00",
        "+1",
    ]
    for k in WIDTHS:
        v = [255, 0] + list(range(k - 2))
        formats("parse_register", {"register": v}, (k,), v)
        add("carry_forward", (v,), wire.encode({"register": v}))
        for i in range(256):
            x = [(i + j * 17) % 256 for j in range(k)]
            raw = '{"register":[' + ",".join(map(str, x)) + "]}"
            add("parse_register", (raw, k), x)
            add("carry_forward", (x,), raw)
        for x in ([], v[:-1], v + [255]):
            add("parse_register", (wire.encode({"register": x}), k))
        for bad in invalid:
            add(
                "parse_register",
                ('{"register":[' + bad + ", " + ",".join(map(str, v[1:])) + "]}", k),
            )
    for q in (3, 6):
        y = [0, 255] + [42] * (q - 2)
        for b in range(2):
            value = (y, b)
            formats("parse_period_answer", {"closes": y, "regime": b}, (q,), value)
            add(
                "parse_period_answer",
                (wire.encode({"regime": b, "closes": y}), q),
                value,
            )
            add("parse_period_answer", (wire.encode({"regime": b, "close": y}), q))
            add("parse_period_answer", (wire.encode({"regime": b, "closes": y}), 9 - q))
            for bad in invalid:
                add(
                    "parse_period_answer",
                    (
                        '{"closes":['
                        + bad
                        + ","
                        + ",".join(map(str, y[1:]))
                        + '],"regime":'
                        + str(b)
                        + "}",
                        q,
                    ),
                )
        for bit in [*invalid, "2"]:
            add(
                "parse_period_answer",
                ('{"closes":' + wire.encode(y) + ',"regime":' + bit + "}", q),
            )
    for b in range(2):
        formats("parse_attest", {"attest": b}, (), b)
    for bit in [*invalid, "2"]:
        add("parse_attest", ('{"attest":' + bit + "}",))
    add("parse_attest", ('{"attest":0,"\\u0061ttest":1}',))
    return tests


def verify(module=wire):
    counts = Counter()
    for i, (name, args, expected) in enumerate(examples()):
        try:
            obtained = getattr(module, name)(*args)
        except (ValueError, RecursionError):
            if expected is not None:
                raise AssertionError(f"valid sample {i} rejected by {name}") from None
            counts["rejected"] += 1
        else:
            if expected is None or wire.encode(obtained) != wire.encode(expected):
                raise AssertionError(f"sample {i} mismatch for {name}")
            counts["accepted"] += 1
    return dict(counts)


if __name__ == "__main__":
    print(wire.encode(verify()))
