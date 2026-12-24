# Sponsor runbook

Only the sponsor initiates live requests, operates the validator and manages the official map bank, rate limits and billing. Keep client configuration, private logs, maps and receipts outside the checkout. The [offline instructions](README.md) do not instantiate a provider client.

| Stage | Design | Required review |
| --- | --- | --- |
| Smoke | A / wipe / soft / 4 / 101 and B / grow / hard / 7 / 102, five periods each | Inspect the first attestation, usage, parsing, flags and projection |
| Pilot | Eight wiped hard trajectories on seeds 201 and 202, A at 4 and 24, B at 7 and 24. Two growing hard trajectories on seed 201, A at 4 and B at 7. Each has 200 periods | Check cost, accuracy, all reached register transitions and first losses. Apply the [decision rule](DECISION.md) |
| Sweep | 64 cells × n fresh paired seeds × 200 periods. Agree n and H3 after the pilot | Preserve the raw evidence. Reconcile actual spend and independently audit results |

No stage initiates the next. All three use the same durable campaign directory and one cost ledger. Smoke and pilot logs are always excluded from the sweep.

## Receipt handling

Use [Chat Completions](https://developers.openai.com/api/reference/resources/chat/subresources/completions/methods/create.md) with [gpt-6-luna](https://developers.openai.com/api/docs/models/gpt-6-luna), effort `none`, default service tier, no tools, no storage and a single nonstreamed choice. Caps are 48 tokens for the readout, 96 for the register and **8 for attestation**. Responses has a minimum output cap of 16. Do not switch endpoints or widen the cap. Live compatibility at eight awaits smoke verification.

Use one worker for smoke. Check the exact first attestation request and receipt, returned model ID, finish status, literal text, parser result and usage. Preserve a credential-free copy for review. Both compact attestation objects occupy six tokens in the local proxy. Inspect actual provider usage.

| Event | Action |
| --- | --- |
| Normal completion with consistent usage | Settle once. Apply the validator to the untouched text. |
| `finish_reason="length"`, `content_filter`, or a refusal with complete usage | Settle once, even for a null body or zero generated tokens. Record the exact reason, text and refusal. Treat that phase as a syntax failure even if a partial reply parses. |
| Failed hard attempt | Use the one ordinary gate retry if available. After the final attempt carry only its valid register. Without one, terminate that trajectory. Other trajectories continue. |
| Failed soft attestation | Retain the existing readout and valid register. Survival fails. No soft retry. Flag truncated or refused attestations separately in the smoke report. |
| Timeout, unresolved request, missing or contradictory usage, unknown status, unexpected tier, invalid model ID or exceeded bound | Stop new dispatches and reconcile. The pending row prevents a blind retry. |

The [adapter](chat_transport.py) disables SDK retries. Disable any additional retries at the transport layer. Supply a conservative, local `input_bound(body)` including role and framing overhead. The planning tokenizer cannot guarantee a bound. Retain every raw provider receipt in a private, append-only, thread-safe `save_receipt(prompt_sha256, response)` sink with a unique identifier. The same prompt digest can occur twice. Capture failed request details privately too. Never put credentials in receipts.

## Cache accounting

The adapter uses [implicit caching](https://developers.openai.com/api/docs/guides/prompt-caching.md) with a 30-minute lifetime. It does not alter message wording or add a conversation identifier. Extract R = `usage.prompt_tokens_details.cached_tokens`, W = `cache_write_tokens` in that same object, I = `prompt_tokens`, O = `completion_tokens`. The ordinary category is I − R − W. The three input categories are disjoint. Require an integer total equal to I + O. At 1,024 prompt tokens or above require both cache counts, including explicit zeros. Below threshold, absent or null optional counts default to zero. Unknown billable usage requires reconciliation. Verify that the installed client forwards the options and retains the raw fields.

At [standard rates](https://developers.openai.com/api/docs/pricing) checked 24 December 2026, settlement in US dollars is

    (0.10 × (I − R − W) + 0.01 × R + 0.125 × W + 0.50 × O) / 1,000,000

Above 272,000 input tokens double all input rates and multiply output rates by 1.5 for the entire request. Recheck pricing before starting. The controller reserves the entire local input bound at ordinary price, adds the 25% write premium whenever eligible, and includes the full output cap. No read discount is assumed in flight. A provider hard limit, sufficient headroom for replication and overhead, and independent billing reconciliation are still necessary.

## Locking and evidence

1. Pin the exact source checkout, validator revision, returned model ID, prices, local input bound, client and private receipt handling. Verify the authoritative parser using `conformance.verify(validator)`. Expect 4,150 accepts and 514 rejects. Each actual parse and canonical carry is also checked. A valid byte array alone cannot identify covert packing. Packing is prohibited.
2. Use `ledger.DEMO` for smoke and `transfer.PRACTICE` for the pilot. For the sweep use `transfer.make_bank(private_label)` or a private `transfer.Bank` of 80 disjoint alphabets. Retain the maps and commitment privately. Share each period's map across cells and seeds.
3. Pin the digest of each stage before observing any of its outputs. [sponsor.FIXED](sponsor.py) binds the common execution, replay, accounting and gate files. The campaign also fixes limits, external spend, model, effort, output caps and validator revision. Each stage adds its report sources, cell order, periods and vocabulary digest. Keep the approved digests outside the data directory. An identity digest alone grants no permission.
4. Start in an empty private directory on durable local storage with reliable file and SQLite locks. Preserve the directory, originals and journal through all stages. Keep the same limit and external spend value. Previously metered calls are added automatically. Never add them again to external spend.
5. After reviewing the pilot with the original checkout, keep that checkout for audit. An agreed analysis-only revision can change the sweep report files in another checkout with the same fixed core. Register the final plan, its SHA-256, the agreed n and both reviewed log digests before any sweep data. A new sweep lock binds these items. No rewrite or rerun of practice data is involved. The controller rechecks the predecessor logs, manifests, operator receipts and journal usage. Changing the execution core or recalculating a mismatched lock cannot silently start a new stage.

## Separate integration examples

The sponsor supplies the names in these snippets. Record each commitment in a separate approval step. Use the independently recorded value during dispatch. Do not paste private values into this repository.

```python
from chat_transport import ChatTransport
from decision import review
from ledger import DEMO
from smoke_report import smoke_report
from sponsor import SweepPlan, digest, protocol_lock, sponsor_run
from transfer import PRACTICE

def commitment(stage, maps, plan=None):
    return digest(protocol_lock(stage, maps, returned_id, validator_revision,
                                sweep_plan=plan))

def factory():
    return ChatTransport(make_client(), input_bound, save_receipt)

common = dict(adapter_factory=factory, parser=validator, model_id=returned_id,
              parser_revision=validator_revision, limit=750, spent=external_spend_usd)
```

**After smoke approval only.** Omit `sweep_alphabet` at calibration if no private bank exists yet. This gives a marked practice projection. Check any anomalies before pilot approval.

```python
smoke = sponsor_run(campaign, stage="smoke", alphabet=DEMO, workers=1,
                    expected_lock=approved_smoke_lock, stage_limit=smoke_cap_usd, **common)
projection = smoke_report(campaign / "smoke" / "complete", smoke["log_sha256"],
                          model=returned_id, parser=validator, sweep_alphabet=sealed_bank)
```

**After pilot approval only.** Keep the original checkout for the review. Check each growing trajectory's ordinary input, cache reads, writes, output, cost and accuracy under `decision["pilot"]["growing"]`. Check `review_flags` and `disagreement_flags` in the pilot report.

```python
pilot = sponsor_run(campaign, stage="pilot", alphabet=PRACTICE, workers=pilot_workers,
                    expected_lock=approved_pilot_lock, approved_smoke=reviewed_smoke_sha,
                    stage_limit=pilot_cap_usd, **common)
decision = review(campaign / "smoke" / "complete", reviewed_smoke_sha,
                  campaign / "pilot" / "complete", reviewed_pilot_sha,
                  model=returned_id, parser=validator, sweep_alphabet=sealed_bank,
                  smoke_lock=approved_smoke_lock, pilot_lock=approved_pilot_lock)
```

**After joint review only.** Construct the plan using the independent registration and reviewed digests. Record `commitment("sweep", sealed_bank, plan)` under the agreed analysis checkout before obtaining separate authorization.

```python
plan = SweepPlan(agreed_n, signed_off_plan_sha, reviewed_smoke_sha, reviewed_pilot_sha)
```

**After sweep approval only.** Check usage and retain evidence. When auditing with `replay.audit`, `analyze.analyze` or `summarize.write_summary`, pass the agreed `seed_count`, exact model ID, bank and validator.

```python
sweep = sponsor_run(campaign, stage="sweep", alphabet=sealed_bank, workers=sweep_workers,
                    expected_lock=approved_sweep_lock, sweep_plan=plan,
                    approved_smoke=reviewed_smoke_sha, approved_pilot=reviewed_pilot_sha,
                    stage_limit=sweep_cap_usd, **common)
```

## Recovery and projections

Use one controller process. Each worker runs a separate trajectory sequentially. Choose concurrency within request and token limits. The controller reserves under one lock and commits a pending SQLite row before each call. Workers may finish outstanding calls after dispatch stops. A known boundary permits exact replay under the identical lock. A pending entry requires manual reconciliation. Preserve the journal, in-progress fragments and receipts. Never delete a row to retry. Journal checksums detect accidental changes and cannot authenticate a sender.

The [compact proxy](results/sizing.json) uses 12 initial framing tokens and four per message. At ordinary input rates without any cache treatment, the ten-seed sweep alone costs about US$406.59 without retries or US$646.79 with all hard periods retried. The ten-run pilot alone costs about US$1.91 or US$4.86 on that basis. These are hypothetical prices. Eligible misses can cost more.

The table gives **combined hypothetical US dollars for all three stages**, before additional margin or replication. Percentages vary the share of the previous eligible reusable prefix read. All other eligible tokens are priced as writes. See [exact counts and scenarios](results/cache-sensitivity.json).

| Seeds | Retries | 0% | 80% | 90% | 95% | 100% |
| ---: | --- | ---: | ---: | ---: | ---: | ---: |
| 10 | None | 508.31 | 142.56 | 96.84 | 73.98 | 51.12 |
| 10 | All hard | 811.17 | 225.88 | 152.72 | 116.14 | 79.56 |
| 20 | None | 1,014.28 | 284.36 | 193.12 | 147.50 | 101.88 |
| 20 | All hard | 1,616.35 | 449.90 | 304.09 | 231.19 | 158.29 |
| 30 | None | 1,520.20 | 426.15 | 289.39 | 221.02 | 152.64 |
| 30 | All hard | 2,421.48 | 673.90 | 455.45 | 346.23 | 237.01 |

For the actual decision use the measured **token shares** specified in [DECISION.md](DECISION.md). The three-stage illustration cannot substitute for calibration. For offline reproduction use tiktoken 0.14.0 with the verified o200k_base file in TIKTOKEN_CACHE_DIR. Run `python3 measure.py` and `python3 cache_sizing.py`. The estimator blocks implicit downloads. The smoke projection uses actual smoke usage and provisional scenarios for later stages. The pilot decision adds the earlier spend, projects the sweep from both stages and applies the 20% allowance. Check taxes, premiums, replication and any other charges independently inside the US$750 ceiling.
