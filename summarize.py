"""A compact, reproducible report of an audited sweep, without automated awards."""

import argparse
from pathlib import Path

from analyze import analyze
from budget import CELLS, SEEDS, PERIODS
from ledger import DEMO
from wire import encode


def pct(v):
    return f"{100 * v:.1f}%"


def report(data):
    verified = data["run"]
    n = data["block_h3"]["seed_pairs"]
    rows = [
        "# Quotient register results",
        "",
        "**Scope. Both arms state how to carry the invariant. These results test carriage and "
        "verification under that convention. They cannot demonstrate unaided discovery.**",
        "",
    ]
    if data["synthetic"]:
        rows += [
            "**Programmed test doubles. No inference. These values do not test H1, H2 or H3.**",
            "",
        ]
    else:
        rows += [
            "**Sponsor log. Check source provenance and deviations before drawing conclusions.**",
            "",
        ]
    rows += [
        f"Log SHA-256 `{verified['log_sha256']}`",
        "",
        f"Observed {verified['rows']:,} of {len(CELLS) * PERIODS * n:,} planned periods. Each cell uses {n} paired seeds.",
        "All rates at period 200 include early terminations in the denominator.",
        "",
        "## Paired contrasts",
        "",
        "| Track | Measure | Mean difference | Exact sign-flip tail |",
        "| --- | --- | ---: | ---: |",
    ]
    for t, c in data["contrasts"].items():
        for title, obj in (
            ("H1 survival", c["h1"]["survival"]),
            ("H1 terminal accuracy", c["h1"]["exact"]),
            ("H2 width by wipe interaction", c["h2"]),
            ("d* minus d*−1 under wiped hard", c["below_threshold"]),
        ):
            rows.append(
                f"| {t} | {title} | {100 * obj['mean']:+.2f} pp | {obj['sign_flip_tail']:.6f} |"
            )
    rows += [
        "",
        "## H3 endpoint diagnostics at period 200",
        "",
        "| Track | Arm | Maximizing k | Strict single peak at d* | Left / right gaps at d* | Nondecreasing |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for t, c in data["contrasts"].items():
        for arm, p in c["h3"].items():
            maxima = ", ".join(map(str, p["maximizers"]))
            gaps = " / ".join(f"{v * 100:+.1f} pp" for v in p["gaps_at_d"])
            rows.append(
                f"| {t} | {arm} | {maxima} | {p['at_d']} | {gaps} | {p['nondecreasing']} |"
            )
    h = data["block_h3"]
    rows += [
        "",
        "## H3 candidate diagnostics for the transfer block, periods 121–200",
        "",
        f"Peak conjunction p = {h['peak_conjunction_p']:.6f}. "
        f"Interaction conjunction p = {h['interaction_conjunction_p']:.6f}. "
        f"Joint p = {h['joint_conjunction_p']:.6f}.",
        h["caveat"],
        "Whole paired seeds are the units. Check the full shape and controls.",
        "",
        "| Track | Arm | Block maxima | Strict shape at d* | Nondecreasing |",
        "| --- | --- | --- | --- | --- |",
    ]
    for t, arms in data["block_profiles"].items():
        for arm, pr in arms.items():
            maxima = ", ".join(map(str, pr["maximizers"]))
            rows.append(
                f"| {t} | {arm} | {maxima} | {pr['at_d']} | {pr['nondecreasing']} |"
            )
    rows += [
        "",
        "| Contrast | Difference | Positive seeds | One-sided paired tail |",
        "| --- | ---: | ---: | ---: |",
    ]
    for label, d in h["comparisons"].items():
        rows.append(
            f"| {label} | {100 * d['difference']:+.2f} pp | {d['positive_seeds']}/{n} | {d['upper_tail']:.6f} |"
        )
    rows += [
        "",
        "## True state and one-step accuracy",
        "",
        "Local accuracy scores the answer from its own incoming register. Dashes indicate k below d*.",
        "Unattempted periods score zero in planned rates. Attempted rates condition on reaching a step.",
        "",
        "| Cell | First held-out | Block exact | Block local | Local attempted | Local planned |",
        "| --- | ---: | ---: | ---: | ---: | ---: |",
    ]
    for label, c in data["cells"].items():
        values = [
            c[k]
            for k in (
                "first_ood_exact",
                "late_exact",
                "late_step",
                "one_step_attempted",
                "one_step_planned",
            )
        ]
        rows.append(
            f"| {label} | "
            + " | ".join("—" if v is None else pct(v) for v in values)
            + " |"
        )
    rows += [
        "",
        "## Every cell at period 200",
        "",
        "| Cell | Exact | Balances | Regime | First try | Survival | Retries | Invalid attempts | Probe coverage |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for key, c in data["cells"].items():
        k = c["counts"]
        rates = " | ".join(
            pct(c["terminal"][field])
            for field in ("exact", "balances", "regime", "first", "survival")
        )
        rows.append(
            f"| {key} | {rates} | {k['retry']} | {k['syntax_failures']} | {pct(c['probe']['coverage'])} |"
        )
    rows += [
        "",
        "The companion JSON retains all period curves, terminal results per seed, held-out probes and gate diagnostics.",
        "A tie or flat profile does not establish a unique peak. A valid negative result must be interpreted under the locked plan.",
        "",
    ]
    return "\n".join(rows)


def write_summary(
    folder,
    digest,
    destination,
    *,
    model="synthetic",
    alphabet=DEMO,
    parser=None,
    seed_count=SEEDS,
):
    data = analyze(
        folder,
        digest,
        model=model,
        alphabet=alphabet,
        parser=parser,
        seed_count=seed_count,
    )
    target = Path(destination)
    target.mkdir(parents=True, exist_ok=False)
    (target / "metrics.json").write_text(encode(data) + "\n", encoding="utf-8")
    (target / "report.md").write_text(report(data), encoding="utf-8")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description="Render a verified practice grid")
    cli.add_argument("folder", type=Path)
    cli.add_argument("digest")
    cli.add_argument("destination", type=Path)
    a = cli.parse_args()
    write_summary(a.folder, a.digest, a.destination)
