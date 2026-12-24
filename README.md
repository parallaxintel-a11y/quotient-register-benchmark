# Quotient register benchmark

**Parallax · LodgeiT #17 · 24 December 2026 · [MIT](LICENSE)**

**Scope. Both verification arms tell the model how to carry the invariant. This experiment measures how well it maintains and verifies a stated invariant. It cannot establish unaided discovery.**

The [wire amendment](https://lodgeit.org/bounties/bounty-17-quotient-register-benchmark/#wire-contract-amendment) defines the task. The [state proof and approved gate](DESIGN.md) give a minimum of four bytes for Track A and seven for Track B. This revision retains the gate, all prompt wording and the 80-map transfer block from [699d656](https://github.com/parallaxintel-a11y/quotient-register-benchmark/tree/699d656730a6fb3b4dca5b03cb4a2ebe1f352cfd). Log hashes change because every reply now records its finish reason, refusal and cache counters.

**Awaiting sponsor review before smoke.** All included observations are programmed fixtures or simulations. No live inference took place here. The sponsor runs each authorized stage privately. There are no empirical verdicts on H1–H3.

## What to check

- [Receipts and recovery](OPERATOR.md). Chat Completions requests exactly eight output tokens for attestation. A metered truncation or refusal settles once and takes the ordinary syntax-failure path. Smoke flags affected attestations. Unknown billing stops dispatch. Reservations include the write premium. Actual settlement separates ordinary input, cache reads, writes and output.
- [Pilot](pilot_report.py). The eight wiped hard trajectories are joined by two growing hard trajectories of 200 periods, A at 4 and B at 7 on seed 201. Accuracy, read share, all token categories and cost are reported per trajectory. The own-register transition diagnostic checks the final proposed bytes at every reached period. It remains separate from the accuracy of the readout.
- [Decision before any sweep](DECISION.md). Compare all-period errors with first losses, simulate absorbing errors with a shared threshold in both wiped arms and examine 10-, 20- and 30-point gaps. The 20-point case drives the recommendation. Include the two growing runs in cost calibration. A floor, power shortfall or budget failure is reported explicitly.
- [Joint review](ANALYSIS.md). H3 and the number of new paired seeds remain open. An approved analysis amendment can use the existing campaign, prior receipts and cumulative spend. No stage starts its successor.

## Reproduce the offline checks

Use the repository root. Tested on CPython 3.12 with SQLite. The harness uses the standard library. Install NumPy 2.3.5 in your own environment for all statistical tests, analysis and the design simulation. No provider SDK is needed for these commands.

```sh
python3 -m unittest -v
python3 conformance.py
python3 verify.py
```

The wire suite has 4,150 accepted and 514 rejected cases. It covers lengths, duplicate keys, whitespace, nested values, booleans, floats and canonical carry text. The [smoke fixture](results/smoke/steps.jsonl) contains one deliberate hard-gate failure to exercise recovery. The [pilot summary](results/pilot-summary.json) is checked against all 2,000 regenerated decisions. Sponsor stages contain no error injection.

Use fresh output paths for the full synthetic log, its audited report and the power study. Allow approximately 200 MiB of disk space. Limit numerical threads for the small matrix operations.

```sh
export OPENBLAS_NUM_THREADS=1
python3 runner.py grid artifacts/grid
python3 verify.py --grid artifacts/grid
python3 summarize.py artifacts/grid 8390bc3f0398105f4b1698058d28c0aff717db455b8cc1ccd5952321ea4071cb artifacts/summary
python3 absorbing.py artifacts/absorbing.json
cmp results/absorbing.json artifacts/absorbing.json
```

To reproduce the pilot alone, run these two commands.

```sh
python3 runner.py pilot artifacts/pilot
python3 pilot_report.py artifacts/pilot 7e6f98ab8cc6633d06f86c00cf1c1adb31f0da03ed99e03ca4b1b0c829855db5 artifacts/pilot.json
```

## What the fixtures test

| Property | Check |
| --- | --- |
| Reference workload | Two tracks × two memories × two verification policies × eight widths × ten paired seeds. Each trajectory has 200 planned periods. |
| Register | One compact reserialized object of 2, 3, 4, 6, 7, 9, 14 or 24 unsigned bytes. |
| Surface | Both tracks use 24 postings per period. With the public substitute bank the mean was 246.796 characters on each track. No paired length differed across 2,000 documents per track. The token proxy averaged 162.7335 on A and 162.7270 on B. |
| Gate independence | On the [synthetic grid](results/grid-summary.json), 23,844 hard attempts passed despite an inexact readout. Unit tests also reject an exact answer paired with a register that violates closure. |
| Integrity | Replay recomputes each prompt digest, decision and score. Changing a recorded score and recomputing the manifest still fails replay. |
| Operator checks | [Smoke calibration](smoke_report.py), [pilot review](pilot_report.py), [cost projections](results/sizing.json), [shared spending guard](spending.py) [cache sensitivities](results/cache-sensitivity.json) and [absorbing simulations](results/absorbing.json). |

The deterministic responder stores the bit and balances when they fit. In narrower registers it replaces the tail with its sum and treats omitted entries as zero at the next step. It ignores extra history even in the growing arm. Such a fixture can check the implementation but says nothing about model ability.

## Auxiliary control

An independent [SQLite fixture](join_counter.py) illustrates a limit of aggregate checks. Equal amounts can hide a missing and a duplicated lookup. A left join grouped by original line exposes counts 2 and 0. Across 512 seeds, it flagged 2,048 constructed corruptions and passed 2,048 clean cases. It cannot detect every one-to-one mapping to the wrong pool. This check is separate from the benchmark.

Developed by Parallax with Codex. The sponsor supplies the authoritative validator, private transfer maps and model access at execution.
