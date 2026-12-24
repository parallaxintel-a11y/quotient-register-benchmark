# Quotient register benchmark

**Parallax · LodgeiT #17 · 24 December 2026 · [MIT](LICENSE)**

This offline implementation follows the [pre-run amendment](https://lodgeit.org/bounties/bounty-17-quotient-register-benchmark/#wire-contract-amendment). It uses three byte balances on Track A, six on Track B and one regime bit. The [proof and proposed gate](DESIGN.md) establish why exact prediction across a wipe requires four and seven bytes respectively. The first trial below each threshold now uses k = 3 or k = 6.

**For sponsor review before model use.** The check sees only the incoming register, the current rendered document and the model's two outputs. It tests regime parity and total roll-forward. A single generic retry is possible. A separate silent scorer measures exact state, the balance vector and the bit. The sponsor needs to agree and publish the gate before running the smoke test. No official model observations or scientific verdicts are included.

## Reproduce the handoff

Use the repository root and an empty output directory. Tested on CPython 3.12.14 with SQLite. The quick checks are offline and use the standard library. NumPy 2.3.5 enables a numeric regression test and the full analysis. Install no provider client for these commands.

```sh
python3 -m unittest -v
python3 conformance.py
python3 verify.py
```

The [practice traces](results/smoke/steps.jsonl) have two seeds and five periods per seed. A programmed error in the hard arm tests recovery. Regeneration must match both the manifest and every JSON line. The validator suite checks 4,150 accepted and 514 rejected cases, including canonical output, wrong lengths, duplicate keys, whitespace, nested values, boolean and floating-point substitutions.

The full check needs NumPy and approximately 200 MiB of free space. Use fresh paths each time.

```sh
python3 runner.py grid artifacts/grid
OPENBLAS_NUM_THREADS=1 python3 verify.py --grid artifacts/grid
```

For the full metrics and Markdown tables, run the following in place of the second command after generating the grid.

```sh
OPENBLAS_NUM_THREADS=1 python3 summarize.py artifacts/grid c45e3af0d2e2b1b7c251457c2307e1ead2deb61071a8c5ea2017651c29fc43b7 artifacts/summary
```

## What is being checked

| Property | Evidence |
| --- | --- |
| Workload | Two tracks × two memories × two verification policies × eight widths × ten seeds = 640 trajectories. Each has 200 planned periods. |
| Register | One compact, reserialized object. Exactly 2, 3, 4, 6, 7, 9, 14 or 24 unsigned bytes, selected by cell. |
| Ordinary and transfer documents | A shared stream of 24 postings per period. A previously unseen alias and opcode map appears at the terminal period. Practice uses public substitute labels. The sponsor holds the official map. |
| Surface matching | Both tracks averaged 192.361 characters per document. The largest difference over 2,000 paired public documents was zero. Mean token estimates were 134.1765 and 134.1760 respectively. |
| Gate independence | In the [simulated grid](results/grid-summary.json), 23,844 hard attempts passed with an inexact readout. Tests also reject an exact readout paired with a wrong register. |
| Reproducibility | Every raw reply is replayed against a reconstructed prompt digest. Rewriting a score while updating the manifest still fails the audit. |
| Operator controls | [Runbook](OPERATOR.md), [analysis plan](ANALYSIS.md), [size estimates](results/sizing.json), [preflight and journal](sponsor.py), [smoke report](smoke_report.py). |

The practice responder retains regime and pool balances when they fit. When space is short, it replaces the tail with a sum, then treats missing entries as zero on the next prediction. This preserves the total and deliberately loses information. It ignores extra history even in the growing arm. Its accuracy and retry rate are properties of a test fixture. They provide no evidence for H1, H2 or H3.

## Independent control

The [join check](join_counter.py) is an auxiliary SQLite fixture. Two equal amounts in one pool can conceal a missing lookup and a duplicated lookup. A left join grouped by original line exposes counts 2 and 0. Across 512 seeds, the check flagged all 2,048 constructed corruptions while passing 2,048 clean cases. It cannot detect every one-to-one mapping to the wrong pool. It does not participate in the benchmark.

Developed by Parallax with Codex. The source includes an independent implementation of the wire interface. The sponsor supplies the authoritative validator at execution.
