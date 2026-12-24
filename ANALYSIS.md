# Analysis plan for sponsor review

**Scope. Both arms supply the storage convention. This benchmark tests maintenance and verification of a stated invariant. It cannot establish that the model would discover the invariant unaided.**

Proposed on 24 December 2026 before any model observations. Lock the source, prompts, parsing rules, model, seed list, stopping policy, measures and sponsor-held vocabulary commitment before official use. The sponsor must agree to the proposed block and analysis. Any subsequent change requires a dated amendment and an account of which data were available.

## Unit and outcome definitions

Use seeds 0 to 9, paired across all 64 combinations of track, memory, verification and width. Each run contains 200 sequential decisions, with a common vocabulary through period 120 and a separate previously unseen sponsor vocabulary for each of periods 121–200. Within a given period, share the same map across tracks, widths, arms and seeds. Each legend covers 24 aliases and three operation words. The growing arm may learn the procedure for using a legend. Retain the first held-out decision and period 200 as separate diagnostics.

Exclude all practice runs. Smoke uses seeds 101 and 102 at five periods. The pilot uses seeds 201 and 202 at 200 periods in four wiped hard settings (A at 4 and 24, B at 7 and 24). Evaluate true-state terminal accuracy and late accuracy, one-step accuracy, trajectory loss, syntax and cost before a sweep. If at most one of eight terminal answers is correct or a pair has no terminal hits and less than 5% late exact accuracy, pause to discuss a floor remedy. Treat syntax failures and early terminations as separate review flags. Even without a flag, stop for explicit review. Never pool practice outcomes into the sweep.

- Full-state exact match requires a valid scored answer with all three closes on A or all six on B and the regime bit correct. Report exact balance-vector match and regime accuracy separately. An invalid scored answer fails all three measures. A subsequent malformed register or invalid self-check does not erase an observed readout score. The final allowed attempt determines the main score. Also report first attempts, syntax failures, retry counts and negative self-attestations separately. The attestation value does not replace the external score.
- At k ≥ q+1, independently form a state from bytes 2 through q+1 of the incoming register and the parity of byte 1. Apply the document from that state. Score every attempt against this one-step answer, including a retry against the same starting state. Ignore spare bytes. Below threshold one-step accuracy is undefined. A malformed answer at an eligible width scores zero. Report both the fraction of reached periods answered correctly and the fraction of all planned periods. The primary one-step diagnostic uses the last allowed answer. Retain first attempts, vector and regime scores in the log. One-step accuracy isolates local work after drift and never replaces accuracy against true history.
- Survival through t requires a correct full state and valid response syntax, including register and any required attestation, at every period through t. A negative but valid attestation is recorded separately. A failed hard gate is also reported separately. Neither verdict replaces the silent score. Report at 1, 5, 25, 50, 100, 150 and 200, using the same fixed denominator including terminated trajectories. Report terminal exact match independently, so a temporary lapse can be distinguished from persistent failure.
- Never impute a valid closing state. A missing valid register ends the trajectory, with remaining periods counted as failures. Only a complete audit is eligible. After a provider interruption replay the verified journal. An ambiguous billed request blocks resumption. No selective reruns, trimming of histories, tuning to held-out outputs or redefinition of the target dimension.
- Measure surface length in both characters and estimated input tokens. Report matched track differences. The count of numerical inputs is 24 on both tracks.

## Pre-specified comparisons

Always report the full accuracy and survival curves. Estimate differences within each paired seed before averaging. Use the ten seeds as the units for uncertainty. For a two-sided sign-flip sensitivity analysis, enumerate the 1,024 sign vectors and count absolute sums at least as extreme as the observed absolute sum. This assumes sign-exchangeable contrasts under the null. It is descriptive and exploratory, with no automatic significance-based awards. Never count the 200 periods as independent replicates.

1. H1. For each track, average the paired hard-minus-soft difference in survival through 200 over both memory policies and all widths. Also report terminal accuracy to diagnose a common survival floor.
2. H2. Inside the hard arm, compute the within-track difference in period-200 exact accuracy between d* and 24. Subtract the corresponding contrast in the unwiped control. Show the entire width-by-memory profile as well. Also report the paired wiped hard contrast between 4 and 3 on A and between 7 and 6 on B as threshold diagnostics. A positive interaction would support a task-indexed narrowing effect. A nonpositive or imprecise contrast is insufficient on its own to establish the opposite.
3. H3. Use the primary paired block test below. Keep the earlier period-200 strict-shape diagnostic and also apply it to the block. List all maximizing widths, require a unique interior maximum at 4 on A or 7 on B, and show the two neighbor gaps. The strict shape must be non-decreasing up to the peak and non-increasing thereafter, with both gaps positive. Look for the same peaks in each control. A plateau, shared small-width peak, monotone saturation or floor requires separate interpretation.

## H3 primary proposal

For each whole seed, compute the proportion of 80 planned transfer decisions with exact full state on the last allowed answer. Early loss contributes zero to subsequent decisions. Preselect d = 4 on A and d = 7 on B. Use widths (2, 3, 4, 6, 7, 9, 14, 24).

1. **Location.** In the wiped hard arm compare accuracy at d with accuracy at each other k, separately by track. All 14 mean differences must be positive.
2. **Specificity.** For each track and arm define local peak height as accuracy at d minus the mean at the two adjacent tested widths (3 and 6 on A, 6 and 9 on B). Compare this height in the wiped hard arm with each of wiped soft, growing hard and growing soft. All six differences must be positive. This tests attenuation in controls. It cannot establish that their peaks are absent.
3. **Single joint decision.** For each contrast, enumerate all 1,024 signs of the ten paired seed differences. Use the fraction of signed sums at least as large as the observed sum, including ties. Report the largest one-sided p within each family and across all 20 contrasts. Require the joint maximum ≤ 0.05. This intersection–union rule tests a conjunction, without treating the individual comparisons as 20 separately corrected discoveries. It relies on independent paired seeds and sign symmetry under a boundary null. Under asymmetry or shared run effects, interpret the tails as sensitivity measures. Never use the 800 within-cell decisions as independent units.

The joint result addresses location and relative prominence. To interpret the full H3 claim, also examine the predeclared shape and controls. A corresponding task-indexed peak in a control contradicts exclusivity even if it is weaker. Report that separately. Do not upgrade evidence for relative prominence into evidence of exclusivity. A failure to detect a peak when almost all trajectories have drifted is inconclusive about peak location. The final verdict must distinguish a contrary pattern from insufficient information.

## Design sensitivity before model use

[The simulation](power.py) uses 4,000 independent replicates per scenario, ten paired seeds per cell, integer hit counts and the same [paired tests](h3.py) as the audit. It simulates correctness indicators only. These are design assumptions, with zero observed model responses.

For the main alternative, probabilities in ascending k order are (0.18, 0.40, 0.70, 0.50, 0.43, 0.36, 0.32, 0.28) on A and (0.10, 0.16, 0.21, 0.32, 0.54, 0.34, 0.29, 0.25) on B in the wiped hard arm. The best rival is 20 percentage points below each peak. Each control uses (0.12, 0.20, 0.27, 0.30, 0.33, 0.35, 0.38, 0.40) and (0.08, 0.11, 0.14, 0.18, 0.21, 0.23, 0.24, 0.25) respectively.

In each replicate a seed shares a difficulty shift u uniform on [−0.08, 0.08] across all settings. Replace p with p′ = p + 2u min(p,1−p). Draw the first indicator with probability p′. For each further period use probability ρ times the previous indicator plus (1−ρ)p′. Conditional on that seed, ρ is lag-one persistence. This stationary model can recover from errors. Irreversible drift can leave far less information. The frozen case tests the limit of no new information.

Screening 40, 60, 80 and 100 periods with seed 39011 gave joint detection of 34.75%, 67.23%, 84.90% and 93.98% at ρ = 0.60. We propose 80 as the shortest screened block above 80% in this scenario, retaining 120 common-vocabulary periods. The sweep stays at 640 × 200. A separate simulation with seed 24122026 gave the following frequencies.

| Scenario | ρ | Block peak only | Joint block test |
| --- | ---: | ---: | ---: |
| Task peaks | 0.00 | 100% | 100% |
| Task peaks | 0.60 | 96.25% | 85.325% |
| Task peaks | 0.95 | 4.925% | 0.950% |
| Frozen outcomes | 1.00 | 0% | 0% |
| Smaller peaks, eight-point gaps | 0.60 | 13.125% | 3.175% |
| Rates scaled down tenfold | 0.60 | 0.125% | 0.025% |
| One tied competitor on A | 0.60 | 4.250% | 3.775% |
| Same peaks in all controls | 0.60 | 95.700% | 0% |
| Flat, common peak at six, or monotone | 0.60 | 0% | 0% |

At ρ = 0.60 the main alternative gave 3,413 joint detections in 4,000 trials, Monte Carlo standard error 0.56 percentage points. The same joint test using period 200 alone passed in 0/4,000. The earlier strict endpoint shape was recovered in 21/4,000, a descriptive diagnostic with a different criterion. The estimates concern the paired tests, without the additional qualitative checks required to interpret the full hypothesis. Zero observed events do not imply an impossible event. See [all inputs, counts, comparisons and Monte Carlo errors](results/power.json).

A long block may be uninformative under severe carry drift. Report the pilot's paired terminal, late, and local outcomes before committing to the sweep. Do not reselect the block using official data or silently substitute one-step accuracy for true-state H3.

## Register recovery

For each track, memory regime, verification arm and width, train an ordinary least-squares probe with an intercept from validated register positions including the declared regime byte to the true current independent balances. Hold out entire seeds, one at a time. Report pooled out-of-seed mean absolute error in byte units, R² when the held-out target has variance, and accuracy of the separately decoded regime using a 0.5 threshold. Keep underdetermined fits via the minimum-norm solution. Exclude periods with missing registers from the probe only and report coverage. These diagnostics do not determine any model prompt. Ordinary numeric error does not account for circular closeness across the modulo boundary.

## Integrity

Record the exact request digest and raw response, token counts and model identifier for each call. Recompute gate decisions, survival, carried arrays and prompt fingerprints from the recorded outputs. Require a complete ordered run list and compare the raw log SHA-256 against a separately delivered digest before interpreting any sponsor-run data. A checksum alone cannot authenticate a sender. Withhold conclusions if any of these checks fail.
