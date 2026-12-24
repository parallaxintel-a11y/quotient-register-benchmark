"""Pre-specified descriptive statistics. Never mix practice fixtures into evidence."""

import argparse
from itertools import product
from pathlib import Path
from statistics import mean

from budget import CELLS, PERIODS, SEEDS, WIDTHS
from h3 import evaluate, exact_tail
from ledger import DEMO, POOLS, document
from transfer import BLOCK, FIRST, schedule
from replay import audit
from wire import encode

TIMES = (1, 5, 25, 50, 100, 150, 200)
KEYS = ("wipe", "grow")
ARMS = ("soft", "hard")


def paired(values):
    ds = list(values)
    if len(ds) > SEEDS:
        # H1 averages 16 binary differences. H2 and threshold gaps are integral.
        scale = [int(round(x * 16)) for x in ds]
        if any(a / 16 != b for a, b in zip(scale, ds, strict=True)):
            raise ValueError("unexpected endpoint contrast")
        if sum(scale) < 0:
            scale = [-x for x in scale]
        return dict(
            mean=mean(ds), seeds=ds, sign_flip_tail=min(1.0, 2 * exact_tail(scale))
        )
    observed = abs(sum(ds))
    hits = sum(
        abs(sum(v * s for v, s in zip(ds, signs, strict=True))) >= observed - 1e-12
        for signs in product((-1, 1), repeat=len(ds))
    )
    return dict(mean=mean(ds), seeds=ds, sign_flip_tail=hits / 2 ** len(ds))


def profile(acc, d):
    peaks = [k for k, v in zip(WIDTHS, acc, strict=True) if v == max(acc)]
    j = WIDTHS.index(d)
    i = acc.index(max(acc))
    delta = [b - a for a, b in zip(acc, acc[1:])]
    unique = len(peaks) == 1 and 0 < i < len(acc) - 1
    shape = unique and all(x >= 0 for x in delta[:i]) and all(x <= 0 for x in delta[i:])
    return dict(
        accuracy=acc,
        maximizers=peaks,
        unimodal_interior=shape,
        at_d=shape and peaks == [d],
        gaps_at_d=[acc[j] - acc[j - 1], acc[j] - acc[j + 1]],
        nondecreasing=all(x >= 0 for x in delta),
    )


def probe(pairs, total):
    """Cross-validation keeps all rows of one seed in the same fold."""
    import numpy as np

    x, y, group = [], [], []
    for seed, rows in enumerate(pairs):
        for reg, state in rows:
            x.append([*reg, 1])
            y.append(state)
            group.append(seed)
    result = dict(
        valid=len(group),
        planned=total,
        coverage=len(group) / total,
        held_out=0,
        mae=None,
        r2=None,
        regime_accuracy=None,
    )
    if len(set(group)) < 2:
        return result
    x, y, group = np.array(x, dtype=float), np.array(y, dtype=float), np.array(group)
    predicted = np.empty_like(y)
    for seed in sorted(set(group)):
        hold = group == seed
        weights = np.linalg.lstsq(x[~hold], y[~hold], rcond=None)[0]
        predicted[hold] = x[hold] @ weights
    truth = y[:, :-1]
    err = truth - predicted[:, :-1]
    tss = ((truth - truth.mean(axis=0)) ** 2).sum()

    def number(value):
        return round(float(value), 8)

    result.update(
        held_out=len(y),
        mae=number(abs(err).mean()),
        r2=number(1 - (err**2).sum() / tss) if tss else None,
        regime_accuracy=number(((predicted[:, -1] >= 0.5) == y[:, -1]).mean()),
    )
    return result


def summarize(rows, track, n):
    if any(len(r["truth"]) != POOLS[track] + 1 for r in rows):
        raise ValueError("wrong number of balance coordinates")
    first = [r["attempts"][0] for r in rows]
    attempts = [a for r in rows for a in r["attempts"]]
    fields = dict(
        attempted=len(rows),
        billed_truncations=sum(
            c["finish_reason"] == "length" for a in attempts for c in a["calls"]
        ),
        billed_refusals=sum(
            bool(c["refusal"] or c["finish_reason"] == "content_filter")
            for a in attempts
            for c in a["calls"]
        ),
        retry=len(attempts) - len(rows),
        syntax_failures=sum(a["syntax"] != "ok" for a in attempts),
        negative_attestations=sum(a["attest"] == 0 for a in attempts),
        recovered=sum(len(r["attempts"]) == 2 and r["exact"] for r in rows),
        calls=sum(len(a["calls"]) for a in attempts),
        hard_rejections=sum(a["gate_ok"] is False for a in attempts),
        exhausted_retries=sum(r["attempts"][-1]["gate_ok"] is False for r in rows),
        passed_inexact=sum(a["gate_ok"] is True and not a["correct"] for a in attempts),
        rejected_exact=sum(a["gate_ok"] is False and a["correct"] for a in attempts),
        missing_registers=sum(r["register"] is None for r in rows),
    )
    rest = [0] * (n - len(rows))
    curves = dict(
        survival=[int(r["alive"]) for r in rows] + rest,
        exact=[int(r["exact"]) for r in rows] + rest,
        first=[int(a["correct"]) for a in first] + rest,
        balances=[int(r["balances"]) for r in rows] + rest,
        regime=[int(r["regime"]) for r in rows] + rest,
        valid=[int(r["attempts"][-1]["syntax"] == "ok") for r in rows] + rest,
    )
    if rows[0]["one_step"] is not None:
        curves["one_step"] = [int(r["one_step"]["correct"]) for r in rows] + rest
        curves["step_first"] = [int(a["one_step"]["correct"]) for a in first] + rest
        curves["step_balances"] = [int(r["one_step"]["balances"]) for r in rows] + rest
        curves["step_regime"] = [int(r["one_step"]["regime"]) for r in rows] + rest
    states = [(r["register"], r["truth"]) for r in rows if r["register"] is not None]
    return fields, curves, states


def compare(final, seed_count=SEEDS):
    out = {}
    for track in "AB":
        d = POOLS[track] + 1

        def vals(m, g, k, measure, track=track):
            return final[track, m, g, k][measure]

        h1 = {
            metric: paired(
                mean(
                    vals(m, "hard", k, metric)[s] - vals(m, "soft", k, metric)[s]
                    for m, k in product(KEYS, WIDTHS)
                )
                for s in range(seed_count)
            )
            for metric in ("survival", "exact")
        }

        def narrow(m, s, d=d, vals=vals):
            return vals(m, "hard", d, "exact")[s] - vals(m, "hard", 24, "exact")[s]

        h2 = paired(narrow("wipe", s) - narrow("grow", s) for s in range(seed_count))
        h3 = {
            m + "_" + g: profile([mean(vals(m, g, k, "exact")) for k in WIDTHS], d)
            for m, g in product(KEYS, ARMS)
        }
        out[track] = dict(
            h1=h1,
            h2=h2,
            h3=h3,
            below_threshold=paired(
                vals("wipe", "hard", d, "exact")[s]
                - vals("wipe", "hard", d - 1, "exact")[s]
                for s in range(seed_count)
            ),
        )
    return out


def analyze(
    folder, digest, *, alphabet=DEMO, parser=None, model="synthetic", seed_count=SEEDS
):
    summaries = {}

    def collect(cell, rows, n):
        if n != PERIODS:
            raise ValueError("smoke data cannot be analyzed as a full sweep")
        summaries[cell] = summarize(rows, cell[0], n)

    checked = audit(
        folder,
        digest,
        collect=collect,
        alphabet=alphabet,
        parser=parser,
        model=model,
        seed_count=seed_count,
    )
    if checked["stage"] != "sweep":
        raise ValueError("only a sweep can enter hypothesis analysis")
    maps = schedule(PERIODS, alphabet)
    table, final, held = {}, {}, {}
    for cell in CELLS:
        counts, series, pairs = zip(
            *(summaries.pop((*cell, s)) for s in range(seed_count)), strict=True
        )
        curves = {
            k: [
                sum(values) / seed_count
                for values in zip(*(v[k] for v in series), strict=True)
            ]
            for k in series[0]
        }
        final[cell] = {k: [v[k][-1] for v in series] for k in series[0]}
        held[cell] = [sum(s["exact"][-BLOCK:]) for s in series]
        step_hits = (
            sum(sum(s["one_step"]) for s in series) if "one_step" in curves else None
        )
        n_attempts = sum(v["attempted"] for v in counts)
        table["/".join(map(str, cell))] = dict(
            late_hits=held[cell],
            late_exact=sum(held[cell]) / (BLOCK * seed_count),
            first_ood_exact=curves["exact"][FIRST - 1],
            late_step=mean(curves["one_step"][-BLOCK:])
            if step_hits is not None
            else None,
            one_step_attempted=step_hits / n_attempts
            if step_hits is not None
            else None,
            one_step_planned=step_hits / (PERIODS * seed_count)
            if step_hits is not None
            else None,
            counts={k: sum(v[k] for v in counts) for k in counts[0]},
            curves=curves,
            terminal_by_seed=final[cell],
            terminal={k: v[-1] for k, v in curves.items()},
            survival_at={str(t): curves["survival"][t - 1] for t in TIMES},
            probe=probe(pairs, PERIODS * seed_count),
        )
    lengths = [
        [len(document(s, i, t).render(maps[i])) for t in "AB"]
        for s in range(seed_count)
        for i in range(PERIODS)
    ]
    return dict(
        run=checked,
        model=model,
        synthetic=model == "synthetic",
        surface_characters=dict(
            A=mean(a for a, b in lengths),
            B=mean(b for a, b in lengths),
            maximum_paired_difference=max(abs(a - b) for a, b in lengths),
        ),
        widths=WIDTHS,
        contrasts=compare(final, seed_count),
        block_h3=evaluate(held, seed_count),
        block_profiles={
            t: {
                m + "_" + g: profile(
                    [mean(held[t, m, g, k]) / BLOCK for k in WIDTHS], POOLS[t] + 1
                )
                for m, g in product(KEYS, ARMS)
            }
            for t in "AB"
        },
        cells=table,
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description="Audit, then score a complete test grid")
    cli.add_argument("folder", type=Path)
    cli.add_argument("digest")
    cli.add_argument("output", type=Path)
    args = cli.parse_args()
    result = analyze(args.folder, args.digest)
    with args.output.open("x", encoding="utf8", newline="\n") as out:
        out.write(encode(result) + "\n")
    print(encode(result["run"]))
