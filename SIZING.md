# Sizing a sequential experiment

There are 2 tracks × 2 memory policies × 2 verification policies × 8 widths × 10 seeds = 640 runs, each with 200 periods. The count is 128,000 initial extractions, plus 64,000 soft re-reads and between zero and 64,000 hard re-extractions. Dependence within a run means later inputs need earlier outputs. A single bulk upload of all requests at once cannot implement the protocol.

The [illustrative model](https://developers.openai.com/api/docs/models/gpt-6-luna) is provisional. These examples use the [standard short-context rates](https://developers.openai.com/api/docs/pricing) checked on 23 December 2026, US$0.10 per million input tokens and US$0.50 per million output tokens. No caching, provider-specific batching, tax, regional premium, smoke, audit or infrastructure retry allowance is taken. The script separately prices requests above 272,000 input tokens. No scenario below crosses that threshold.

| Planning assumptions | Input tokens | Output tokens | Illustrative US dollars |
|---|---:|---:|---:|
| Initial estimate, no hard retries | 4,959,040,000 | 15,872,000 | 503.84 |
| All hard steps retried, same mean history length | 6,618,880,000 | 23,552,000 | 673.66 |
| All hard steps retried, 160 more retained tokens per hard step | 7,637,760,000 | 23,552,000 | 775.55 |
| Longer outputs and longer retained histories, all hard steps retried | 10,625,920,000 | 35,328,000 | 1,080.26 |

Rows one and two hold history growth constant. Row three retains failed attempts, which raises replay costs. These scenarios do not define a spending limit. With 900 tokens for the fresh input, 500 per retained step and 160 extra for a second read, the baseline input count is 192000 × 900 + 480 × 500 × (0 + … + 199) + 64000 × 160. The extractor is budgeted at 120 output tokens and the soft confirmation at 8.

## Independent size check on compact synthetic messages

`measure.py` counts each new message once and adds each retained component to every subsequent request in that trajectory. It keeps both attempts after a failed hard check. The estimate allows four tokens per message and twelve for initial framing. [sizing.json](results/sizing.json) contains per-track counts across all seeds, including lengths at the end of 200 steps. Each synthetic scenario spans 128,000 periods.

| Policy | Input tokens | Output tokens | Longest request, input tokens | Illustrative US dollars |
|---|---:|---:|---:|---:|
| No hard retries | 2,503,469,752 | 6,197,720 | 70,579 | 253.45 |
| Retry every hard step once | 3,709,492,892 | 9,264,580 | 88,281 | 375.58 |

Here the prompts and synthetic responses are much shorter. **o200k_base is a sizing proxy.** The script counts synthetic messages locally. Calibrate against provider usage before starting. Five periods alone cannot validate a 200-period cost. Replaying a growing history makes cumulative input grow quadratically. A longer serializer, different tokenization, failed responses, or unseen permutation can increase cost.

Optional measurement replay requires the external Python dependency tiktoken 0.14.0 and its standard o200k_base cache. Point TIKTOKEN_CACHE_DIR to the existing cache, then run `python3 measure.py`. Missing or altered cache data causes a local failure. No tokenizer data or third-party code is included. `python3 -m unittest -v` needs neither the dependency nor that cache.
