# Sponsor runbook

The sponsor owns all live requests, the private validator, the official vocabulary bank, rate limits and spend decisions. Keep clients, receipts, logs and maps outside the repository. The offline commands in the [README](README.md) never construct a provider client.

## Order of decisions

| Stage | Runs | Purpose | Stop point |
| --- | --- | --- | --- |
| Smoke | A / wipe / soft / 4 / 101 and B / grow / hard / 7 / 102, five periods each | Verify wire, billing, eight-token attestation, early accuracy and projected cost | Review logs and projection before authorizing pilot |
| Pilot | A at k = 4 and 24, B at k = 7 and 24, each wiped hard, seeds 201 and 202, 200 periods | Separate cumulative loss from local transition errors | Review all eight traces, terminal and late floor checks and remaining budget |
| Sweep | 64 cells × seeds 0–9, 200 periods | Locked comparison after approval | Preserve raw evidence for audit and analysis |

No automatic continuation. For a clean first check of attestation, keep the smoke stage at one worker. It starts with the soft trajectory. Inspect the request and receipt for the first attestation. A malformed response or truncation, missing phase, unusable accuracy, unexpected price or cost projection requires review. A pilot floor calls for an agreed amendment before running more data. Keep any new decision and the evidence that motivated it dated and separate.

## Transport and eight-token check

The [model guide](https://developers.openai.com/api/docs/models/gpt-6-luna) lists Chat Completions with reasoning effort `none`. The [Chat Completions reference](https://developers.openai.com/api/reference/resources/chat/subresources/completions/methods/create.md) describes `max_completion_tokens` as a positive integer. The [Responses reference](https://developers.openai.com/api/reference/resources/responses/methods/create.md) specifies a minimum of 16 for `max_output_tokens`. Use the Chat adapter here. Never substitute a 16-token request or enforce eight only after generation.

The adapter sends `max_completion_tokens=8` for attestation, 48 for readout and 96 for register. Both compact attestations `{"attest":0}` and `{"attest":1}` occupy six tokens in the local o200k_base proxy. That checks formatting only. **Live acceptance at eight is unverified.** Confirm the exact request, returned model, stop reason, body, usage of at most eight tokens and valid parsed attestation in the sponsor's smoke log. If refused or truncated, preserve the receipt and stop. Do not widen the cap, issue a fallback call or silently change endpoints.

Use one stateless transport per trajectory. The supplied [adapter](chat_transport.py) takes a sponsor-owned client with current Chat Completions support. It disables SDK retries and uses a single nonstreamed response, default service tier, reasoning effort none, no tools, no storage and explicit caching mode with no breakpoints. Confirm that the provider and SDK honor these controls, with no external retries or hidden charges. Log receipts privately without credentials.

- `input_bound(body)` must return a conservative positive integer upper bound on billed input tokens for the supplied Chat parameters **locally**, including every role and framing overhead. Validate this bound against the provider's tokenizer and limits. Do not use the planning proxy as a guaranteed bound.
- `save_receipt(prompt_sha256, response)` must retain each receipt, its request ID and all usage fields in private, append-only, thread-safe storage. Two calls may share a prompt hash. Use unique receipt identifiers. Preserve failure and timeout details in the sponsor transport layer as well.
- A custom adapter may instead implement `input_bound(request)` and `answer(request)` on a `runner.Request`. The latter returns `runner.Reply(raw, inputs, outputs, model)` with untouched text, complete positive usage counts and exact model revision. Preserve the supplied role sequence. Never add previous response IDs, conversation state, tools or truncation.

## Freeze and integrate

1. Agree and publish the [gate](DESIGN.md). Freeze the [analysis plan](ANALYSIS.md), prompt, transfer design, parser, model revision, pricing, allowed settings and source. Use the exact checkout and keep operator scripts elsewhere. The lock covers the root Python and Markdown files, LICENSE, model, caps, dates encoded in the protocol, parser revision, cell order, stage, periods and vocabulary digest. Pin sponsor-side components separately.
2. Verify the sponsor parser with `conformance.verify(validator)`. Expect 4,150 accepts and 514 rejects. The harness also compares it with the local parser on actual replies. Re-serialize the parsed register before each wipe. For example, `{"closes":[18,251,246],"regime":1}` allows `{"register":[1,18,251,246]}` at k = 4. Array validity alone cannot reveal an agent's private encoding. Packing is expressly prohibited. The counting proof already grants every possible byte pattern.
3. Use `ledger.DEMO` for smoke and `transfer.PRACTICE` for the pilot. If approved, create the sweep bank in private with `transfer.make_bank(private_label)` or supply a `transfer.Bank` of 80 disjoint `ledger.Alphabet` objects. Each has 24 ordered aliases plus keep, flip and swap words. Commit to the bank and record the three lock digests independently of the run folder before observing data. Preserve the exact maps along with the seed.
4. Create an empty private campaign folder on a local durable filesystem with reliable file and SQLite locks. Keep the same folder, cap, returned model revision, source and external spend through all stages. Enforce an independent overall hard cost control on the sponsor side. If the service cannot enforce the agreed limits, stop for review.

These are separate sponsor-side integration examples. The caller supplies its own client factory, local input bound, receipt sink, validator, approvals, private paths and limits. Record the result of the following function independently for each stage. Do not calculate an approval during dispatch.

```python
from chat_transport import ChatTransport
from ledger import DEMO
from sponsor import digest, protocol_lock, sponsor_run
from transfer import PRACTICE
from smoke_report import smoke_report
from pilot_report import pilot_report

def commitment(stage, maps):
    return digest(protocol_lock(stage, maps, returned_id, validator_revision))

def factory():
    return ChatTransport(make_client(), input_bound, save_receipt)

common = dict(
    adapter_factory=factory, parser=validator, model_id=returned_id,
    parser_revision=validator_revision, limit=750, spent=external_spend_usd,
)
```

After smoke authorization only, run the two short trajectories. Calibrate in the sponsor environment to keep the bank private. If the bank is unavailable, omit `sweep_alphabet` to obtain a clearly marked practice projection.

```python
smoke = sponsor_run(
    campaign, stage="smoke", alphabet=DEMO, workers=1,
    expected_lock=approved_smoke_lock, stage_limit=smoke_cap_usd, **common,
)
projection = smoke_report(
    campaign / "smoke" / "complete", smoke["log_sha256"],
    model=returned_id, parser=validator, sweep_alphabet=sealed_bank,
)
```

After reviewing the smoke receipt, verified log, actual usage and projection, stop for pilot approval. Once authorized, use the independently approved smoke log SHA-256.

```python
pilot = sponsor_run(
    campaign, stage="pilot", alphabet=PRACTICE, workers=pilot_workers,
    expected_lock=approved_pilot_lock, approved_smoke=reviewed_smoke_sha,
    stage_limit=pilot_cap_usd, **common,
)
review = pilot_report(
    campaign / "pilot" / "complete", pilot["log_sha256"],
    model=returned_id, parser=validator,
)
```

Inspect both true-state and own-register results. For each pair, flag no terminal hits together with late accuracy below 5%. Also flag at most one terminal hit across all eight, syntax errors or early stops. Review cost using actual charges for the first two stages plus the revised sweep projection. A digest identifies a reviewed log. The sponsor must separately authorize a sweep.

```python
sweep = sponsor_run(
    campaign, stage="sweep", alphabet=sealed_bank, workers=sweep_workers,
    expected_lock=approved_sweep_lock, approved_smoke=reviewed_smoke_sha,
    approved_pilot=reviewed_pilot_sha, **common,
)
```

## Parallelism, cost and recovery

The controller admits one process per campaign. Each worker advances one independent trajectory at a time. Messages inside a trajectory remain strictly sequential. The controller joins output in protocol order, independent of completion order. Start conservatively and set the worker count within both requests/minute and tokens/minute limits. Apply provider-specific pacing without changing prompts. For 320,000 calls at 1–2 seconds each, 16 fully utilized workers would need roughly 5.6–11.1 hours before retries, storage, rate limits or tail effects. This is an idealized calculation. Actual throughput depends on the provider and the operator's hardware.

- Before dispatch, reserve the input bound plus the entire output cap under a common lock and commit a pending row to SQLite with full synchronization. Release the lock during the API call. Settle against returned usage. All in-flight reservations, previous stages and external spend count toward the same ceiling. An optional stage cap can tighten it. Never reduce `spent` or start a fresh campaign to bypass remaining funds.
- A pause at a known boundary permits replay under the identical lock and cost settings in the same folder. Previously settled events are counted once. Each stored request fingerprint must agree. Sealed stages cannot be run twice. Prior sealed logs are rehashed before later stages. Journal checksums detect accidental changes and do not authenticate a sender.
- An unresolved dispatch, receipt failure, timeout, invalid usage, model mismatch or unexplained cost stops the job. Already dispatched requests may still settle. A pending entry blocks resumption until manual reconciliation. Never erase it to force a retry. Preserve the entire folder, including journals and in-progress fragments. Do not fill gaps or trim histories.

## Planning arithmetic

Checked 24 December 2026. Reconfirm [standard rates](https://developers.openai.com/api/docs/pricing) before use. The proxy charges US$0.10 per million uncached input and US$0.50 per million output tokens. Above 272,000 input tokens in one request, apply 2× input and 1.5× output to the whole request. None of these scenarios crossed that threshold.

| Scope | Scenario | Calls | Input tokens | Output tokens | Max input | US dollars |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Sweep | No hard retries | 320,000 | 4,039,493,160 | 5,280,000 | 68,164 | 406.59 |
| Sweep | Every hard period retried | 448,000 | 6,429,213,624 | 7,728,000 | 82,709 | 646.79 |
| All three stages | No hard retries | 323,225 | 4,040,740,716 | 5,361,150 | 68,164 | 406.75 |
| All three stages | Every hard period retried | 454,435 | 6,431,967,597 | 7,890,140 | 82,709 | 647.14 |

These [compact synthetic scenarios](results/sizing.json) are estimates. They include all retained visible content in the growing arm, 12 initial framing tokens and four per message. No cache discounts, regional premiums, additional runs, transport retries or taxes are assumed. Longer outputs, different maps, overhead or price changes can consume the US$102.86 remaining in the higher scenario. The bounty also mentions an independent 10% replication. A pro-rata allowance adds roughly US$40.66 or US$64.68, giving US$447.41 or US$711.82 for all stages plus replication. A random subset can cost more, especially if it contains more long transcripts. Reserve funds for any such work inside the ceiling in advance by reducing the campaign limit and track that work separately. Avoid counting it twice as external spend. Only the sponsor knows actual charges. Reconcile them separately and reserve any overhead within the ceiling.

For offline sizing use tiktoken 0.14.0 with the verified o200k_base file in TIKTOKEN_CACHE_DIR and run `python3 measure.py`. Downloads are blocked by the estimator. The smoke report applies the maximum observed ratio of billed to proxy input with a floor of one and adds the largest observed excess over compact JSON per phase up to its cap. It updates the cost of retaining outputs. An incomplete trajectory or missing phase withholds calibration. Five periods cannot validate a 200-period transcript.

## Evidence to return

Send the audited logs, manifest, usage and projection for each reviewed stage, with the SHA-256 recorded independently. Include requested and returned model IDs, exact source and validator revisions, locked map commitment and any deviations. Keep keys and billing credentials private. Preserve raw receipts on the sponsor side. After official map release, audit with `summarize.write_summary(folder, digest, output_path, model=returned_id, alphabet=sealed_bank, parser=validator)` on the complete sweep. Review provenance, controls and limitations before writing verdicts.
