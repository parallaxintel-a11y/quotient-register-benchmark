# Quotient register benchmark

**Parallax · LodgeiT #17 · 24 December 2026 · [MIT](LICENSE)**

**Scope. Both verification arms tell the model how to carry the invariant. This experiment measures how well it maintains and verifies a stated invariant. It cannot establish unaided discovery.**

This revision implements the [wire amendment](https://lodgeit.org/bounties/bounty-17-quotient-register-benchmark/#wire-contract-amendment) and proposes an 80-period transfer block for sponsor approval. The [state proof](DESIGN.md) gives a minimum of four bytes for Track A and seven for Track B. The experiment keeps the number of entities, periods, seeds and model trajectories fixed.

**Status.** All results here come from deterministic software checks or simulations. No live request has been made for this release. There are no model observations or verdicts on H1–H3. The sponsor publishes the agreed gate, checks the eight-token cap on its account and reviews each stage separately.

## What changed before inference

- **Free spare bytes.** [The gate](gate.py) sums only positions 2 through q+1 in both registers, stopping at the register end. Wider registers can carry arbitrary valid bytes beyond those positions. Both prompts explicitly permit this.
- **Two scores per answer where k ≥ d*.** [Silent scoring](runner.py) tracks both the true history and the correct transition from the model's own incoming balances and regime. It logs every attempt. For instance, after one bad carry, a correct update can pass the second measure while missing the first.
- **Three separately reviewed stages.** The two five-period checks precede eight 200-period pilots under a hard wipe and hard gate, using A at 4 and 24, B at 7 and 24, and two new seeds. The locked sweep still has 640 runs. No stage starts the next.
- **H3 proposal.** Score full-state accuracy over periods 121–200 using a new held-out vocabulary each period. Compare whole paired seeds. Keep period 200 and the original shape checks visible. See the [analysis plan and power study](ANALYSIS.md) for assumptions, sensitivity to persistent errors and limits on interpretation.
- **Parallel execution.** The [sponsor runbook](OPERATOR.md) describes independent trajectories sharing one reservation ledger and a US$750 overall ceiling. The [Chat Completions adapter](chat_transport.py) requests exactly eight output tokens for attestation. Live compatibility awaits the sponsor's smoke check.

## Reproduce the offline checks

Use the repository root. Tested on CPython 3.12 with SQLite. The harness uses the standard library. Install NumPy 2.3.5 in your own environment for all statistical tests, analysis and the design simulation. No provider SDK is needed for these commands.

```sh
python3 -m unittest -v
python3 conformance.py
python3 verify.py
```

The wire suite has 4,150 accepted and 514 rejected cases. It covers lengths, duplicate keys, whitespace, nested values, booleans, floats and canonical carry text. The [smoke fixture](results/smoke/steps.jsonl) contains one deliberate hard-gate failure to exercise recovery. The [pilot summary](results/pilot-summary.json) is checked against all 1,600 regenerated decisions. Sponsor stages contain no error injection.

Use fresh output paths for the full synthetic log, its audited report and the power study. Allow approximately 200 MiB of disk space. Limit numerical threads for the small matrix operations.

```sh
export OPENBLAS_NUM_THREADS=1
python3 runner.py grid artifacts/grid
python3 verify.py --grid artifacts/grid
python3 summarize.py artifacts/grid d771b21b0e46046c25894fb1b1121c0ab0885beb1f13df52650480c64108eae9 artifacts/summary
python3 power.py artifacts/power.json
```

To reproduce the pilot alone, run these two commands.

```sh
python3 runner.py pilot artifacts/pilot
python3 pilot_report.py artifacts/pilot 96514c5a9c3362945f12f977bd57e2c9293b9e7e03d70d9e3040987b946aaf8a artifacts/pilot.json
```

## What the fixtures test

| Property | Check |
| --- | --- |
| Workload | Two tracks × two memories × two verification policies × eight widths × ten paired seeds. Each trajectory has 200 planned periods. |
| Register | One compact reserialized object of 2, 3, 4, 6, 7, 9, 14 or 24 unsigned bytes. |
| Surface | Both tracks use 24 postings per period. With the public substitute bank the mean was 246.796 characters on each track. No paired length differed across 2,000 documents per track. The token proxy averaged 162.7335 on A and 162.7270 on B. |
| Gate independence | On the [synthetic grid](results/grid-summary.json), 23,844 hard attempts passed despite an inexact readout. Unit tests also reject an exact answer paired with a register that violates closure. |
| Integrity | Replay recomputes each prompt digest, decision and score. Changing a recorded score and recomputing the manifest still fails replay. |
| Operator checks | [Smoke calibration](smoke_report.py), [pilot review](pilot_report.py), [cost projections](results/sizing.json), [shared spending guard](spending.py) and [power simulation](results/power.json). |

The deterministic responder stores the bit and balances when they fit. In narrower registers it replaces the tail with its sum and treats omitted entries as zero at the next step. It ignores extra history even in the growing arm. Such a fixture can check the implementation but says nothing about model ability.

## Auxiliary control

An independent [SQLite fixture](join_counter.py) illustrates a limit of aggregate checks. Equal amounts can hide a missing and a duplicated lookup. A left join grouped by original line exposes counts 2 and 0. Across 512 seeds, it flagged 2,048 constructed corruptions and passed 2,048 clean cases. It cannot detect every one-to-one mapping to the wrong pool. This check is separate from the benchmark.

Developed by Parallax with Codex. The sponsor supplies the authoritative validator, private transfer maps and model access at execution.
