# Quotient register benchmark

How much memory does a system need to carry a ledger forward when the entity names change? This repository builds two synthetic ledgers with 24 posting amounts each. One needs four memory slots for exact recovery after a wipe. The other needs seven. The [state bound](DESIGN.md) spells out when this claim holds.

**Stage: offline prototype for [LodgeiT research bounty 17](https://www.lodgeit.org/bounties/bounty-17-quotient-register-benchmark/).** The fixtures use a reference state to generate example responses. They can test the machinery and estimate message sizes. They provide no evidence of model accuracy. No live model evaluation has taken place.

## Reproduce the checks

Run the following commands from the repository root. The core checks use only Python 3.11+ with SQLite. They were tested on Python 3.12.14. They require no credentials, data downloads or external services.

```sh
python3 -m unittest -v
python3 verify.py
```

| Command | What to inspect |
| --- | --- |
| `python3 ledger_mock.py` | [Two five-period traces](results/smoke.jsonl) with deterministic fingerprints. The second injects a bad close and tests the retry path. |
| `python3 join_counter.py` | [A separate 512-seed integrity check](results/join-output.txt) over 2,048 paired cases. |
| `python3 budget.py` | [Token arithmetic](results/estimate.json) for both gates, including the cost of replaying the growing transcript. |
| `python3 measure.py` | Optional full-grid [token estimates](results/sizing.json) on synthetic messages. See [setup and interpretation](SIZING.md). |

## Why count joins per line?

A missing lookup and a duplicated lookup can cancel out. Suppose lines 1 and 2 each post 30 units to the same pool. A corrupted mapping can send line 1 to the pool twice and drop line 2. The joined row count is still two and the total is still 60. A left join grouped by the original line returns **2, 0** instead of **1, 1**.

[The independent SQL test](join_counter.py) compares that count with a Python counter. Across 512 seeds, two pool counts and two representations of the entity labels, it flagged all 2,048 constructed corruptions and accepted all 2,048 clean controls. The test targets this specific failure. A one-to-one mapping to the wrong pool could still pass a multiplicity check.

## Experimental scope

| Dimension | Values |
| --- | --- |
| Track | A has three shared pool balances and a regime. B has six balances and a regime. |
| Memory | Only the fixed register survives a wipe. The growing control retains the conversation. |
| Verification | A soft re-read or a deterministic parity and roll-forward check with one retry. |
| Register width | 2, 4, 5, 6, 7, 9, 14, 24 |
| Workload | 64 cells × 10 seeds × 200 periods = 128,000 initial extractions |

The [generator](ledger_mock.py) provides matched postings and a fixed positional wire format. The [meter](measure.py) accounts for retained messages. No prompt is sent to a model. The local validator checks wire syntax and bounds. It cannot infer whether an otherwise legal integer hides multiple values.

For a scored experiment, the official parser and held-out permutation must be integrated, the analysis plan frozen, and the execution budget agreed in advance. The model-facing runner must isolate each wiped request and preserve complete histories elsewhere. The [design notes](DESIGN.md) separate the counting proof from any empirical prediction.

## Authorship and licence

Parallax developed this prototype with assistance from OpenAI Codex. The design is a proposal for the public research brief. No endorsement or award is implied.

[MIT License](LICENSE) © 2026 parallaxintel-a11y.
