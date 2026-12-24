# Sponsor runbook

The repository provides an offline harness. LodgeiT owns the transport, verifier module, private transfer alphabet, model calls, billing cap, and approval to proceed. Secrets and private logs stay outside the repository. No command in the README contacts a provider.

## Before the smoke test

1. Review and publish the [gate rule and state proof](DESIGN.md). Lock the [analysis](ANALYSIS.md), first-attempt policy, terminal transfer convention, generator, prompts and cell list before collecting official data.
2. Keep the sponsor validator in a separate importable module. The harness calls its four functions and compares values and rejections with a local implementation. Run `conformance.verify(validator)`. It must agree on all 4,664 cases.
3. Provide an adapter implementing the two methods below. Confirm model and service limits, including the eight-token attestation, on the sponsor side. A provider that cannot enforce the caps requires review before use.
4. Pin the source and returned model revision, keep the map commitment and lock digest independently, and impose a separate provider-side hard cost limit. Use one job owner. Never run a second copy against an interrupted job.

## Transport contract

The sponsor's factory returns a stateless adapter per trajectory. The adapter receives a `runner.Request` with an ordered tuple of (role, text) messages, phase, requested model, effort, output cap and a prompt digest. Dispatch exactly the messages given. Use gpt-6-luna with reasoning effort none. Disable tools, automatic retries, previous response IDs, conversation state and truncation. Retain all visible role messages on growing calls. Provider input limits, usage and status must be checked by the adapter.

- `input_bound(request)` returns a conservative positive integer upper bound on all billed input tokens, including framing, without generating an answer.
- `answer(request)` returns `runner.Reply(raw, inputs, outputs, model)` for a complete response. Supply untouched text, actual positive counts and the exact returned model ID. Respect caps of 48 for the readout, 96 for the register and 8 for attestation. A transport failure or incomplete response must raise an exception. Preserve raw provider usage and request receipts separately.

For example, a Track A readout can be `{"closes":[18,251,246],"regime":1}`. A matching k = 4 register is `{"register":[1,18,251,246]}`. Only the canonical register object crosses a wipe. A soft read produces `{"attest":0}` or `{"attest":1}`. The reference interface permits one trailing LF and rejects other outer whitespace. Structural byte validation alone cannot infer whether a model privately used an encoded convention. Packing is prohibited in the prompt. The state lower bound already allows arbitrary encoding within the byte budget.

## Operator sequence

These are integration examples for the sponsor's own environment. The sponsor must supply the adapter, parser module, pinned revisions, externally recorded commitments and output paths. The examples make no assumption about API credentials.

```python
from ledger import DEMO
from sponsor import digest, protocol_lock, sponsor_run
from smoke_report import smoke_report

plan = protocol_lock(True, DEMO, returned_id, validator_revision)
# Compare with the digest recorded independently at lock time.
if digest(plan) != approved_practice_lock:
    raise RuntimeError("practice plan changed")
receipt = sponsor_run(
    "private/practice", smoke=True, adapter_factory=factory,
    parser=validator, alphabet=DEMO, model_id=returned_id,
    parser_revision=validator_revision, expected_lock=approved_practice_lock,
    limit=practice_cap_usd,
)
projection = smoke_report(
    "private/practice/complete", receipt["log_sha256"],
    model=returned_id, parser=validator, sweep_alphabet=held_out_map,
)
```

Practice uses A / wipe / soft / 4 / 101 and B / grow / hard / 7 / 102 with five periods each. Synthetic error injection is off in sponsor mode. Review first and final exact matches, balance and regime accuracy, token usage, syntax failures and early termination. If performance is at floor, stop and agree on next steps before altering effort or model. Send the results and revised projection for approval. The program never starts the sweep automatically.

After explicit sponsor approval, the same integration uses a new folder, `smoke=False`, the held-out alphabet, its separately approved lock, `limit=750` or less, and the approved smoke log digest as `approved_smoke`. The digest is a record of which practice result was reviewed. It does not authenticate approval. The held-out map is a `ledger.Alphabet` of 24 ordered aliases and three distinct operator words, disjoint from the public practice alphabets. Do not put its content in the public repository.

## Spending and recovery

The meter checks the input bound plus maximum output charge before each dispatch, then accounts for reported usage. Set `spent` to any cost charged against the same budget **outside** this job. Keep it constant when resuming. Use a local filesystem with reliable SQLite locking. Keep the private parent directory, its journal and all in-progress directories together.

- If interruption occurred between calls, rerun with the identical lock, external spending, cap and folder. Stored responses replay in order and count once. A finished job refuses another run.
- The journal records a unique pending row before each dispatch. If a response cannot be accounted for, automatic resumption stops. Reconcile that call against provider records before considering recovery. There is no automatic reissue or deletion of ambiguous calls.
- A changed protocol, different cap, unexpected model, mismatched prompt, incomplete log or unexplained provider usage must be investigated. Never fill in missing model answers or silently skip cells. Only a completed log directory is eligible for analysis.

## Cost projection

The [standard model rates](https://developers.openai.com/api/docs/pricing) used for planning were checked on 23 December 2026. Reconfirm the [model limits](https://developers.openai.com/api/docs/models/gpt-6-luna) and rates before running. The proxy charges US$0.10 per million input tokens and US$0.50 per million output tokens. Above 272,000 input tokens per request, input cost doubles and output cost is multiplied by 1.5. No simulated request entered that tier.

| Planning scenario | Calls | Input tokens | Output tokens | Max input | Estimated US dollars |
| --- | ---: | ---: | ---: | ---: | ---: |
| No hard retry | 320,000 | 3,847,568,400 | 5,280,000 | 62,401 | 387.40 |
| Every hard period retried once | 448,000 | 6,160,518,960 | 7,728,000 | 76,946 | 619.92 |

These are compact synthetic scenarios, not bounds. The proxy includes 12 initial framing tokens, four per message and all previous visible content for the growing arm, including failed attempts. It excludes smoke, independent reruns, tax, surcharges and transport retries, with no assumed cache discount. Longer transcripts or different tokenization can exceed the ceiling. The local test double's unit counts serve only to exercise accounting and cannot be used for calibration.

For the optional estimator, supply tiktoken 0.14.0 and set TIKTOKEN_CACHE_DIR to the existing verified o200k_base cache. Run `python3 measure.py` for the public template. The cache is checked before use and implicit downloads are blocked. The smoke report replays the actual short log. It scales projected input by at least one and otherwise the largest observed actual-to-proxy input ratio, and adds the largest observed nonnegative per-phase output excess over compact JSON, capped at the phase limit. It updates the cost of retaining those answers in future messages. If either trajectory is incomplete or a phase is missing, the calibrated projection is withheld. Five steps cannot validate a 200-period history. A provider-side hard cap remains essential.

## Returning the evidence

Preserve the original folder, code and validator revisions, map commitment, requested and returned model IDs, raw response records, actual usage and any deviations. Share the log SHA-256 separately. Never include credentials. For the two-seed trial, send the verified practice log and observed usage for review. For the locked sweep, supply the approved map when released. The analysis can then run with `summarize.write_summary(folder, digest, output_path, model=returned_id, alphabet=held_out_map, parser=validator)`. It verifies all decision records before generating the full metrics and tables. A human review of provenance and the three hypotheses precedes the final write-up.
