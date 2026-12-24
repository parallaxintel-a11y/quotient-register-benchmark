# Analysis plan for sponsor review

**Scope. Both arms supply the storage convention. This benchmark tests maintenance and verification of a stated invariant. It cannot establish that the model would discover the invariant unaided.**

The gate and period 121–200 transfer block are approved. H3 and the sweep size remain open until the pilot is reviewed. Before smoke, freeze the execution core, accounting, validator and model. Before the pilot, freeze the [sizing rule](DECISION.md). Before a sweep, agree on a dated analysis plan, fresh seed list, source, stopping policy and sponsor-held vocabulary commitment. Document any subsequent changes and which data were available.

## Unit and outcome definitions

Use seeds 0 through n−1 for one agreed n in {10, 20, 30}, paired across all 64 combinations of track, memory, verification and width. Each run contains 200 sequential decisions, with a common vocabulary through period 120 and a separate previously unseen sponsor vocabulary for each of periods 121–200. Within a given period, share the same map across tracks, widths, arms and seeds. Each legend covers 24 aliases and three operation words. The growing arm may learn the procedure for using a legend. Retain the first held-out decision and period 200 as separate diagnostics.

Exclude every practice run. Smoke uses seeds 101 and 102 at five periods. The 200-period pilot uses 201 and 202 in four wiped hard settings (A at 4 and 24, B at 7 and 24) plus seed 201 in two growing hard settings (A at 4, B at 7). The [review rule](DECISION.md) covers retention costs, accuracy floors and the distinction between a local register error and an incorrect readout. Every stage ends with a review.

- Full-state exact match requires a valid scored answer with all three closes on A or all six on B and the regime bit correct. Report exact balance-vector match and regime accuracy separately. An invalid scored answer fails all three measures. A subsequent malformed register or invalid self-check does not erase an observed readout score. The final allowed attempt determines the main score. Also report first attempts, syntax failures, retry counts and negative self-attestations separately. The attestation value does not replace the external score.
- At k ≥ q+1, independently form a state from bytes 2 through q+1 of the incoming register and the parity of byte 1. Apply the document from that state. Score every attempt against this one-step answer, including a retry against the same starting state. Ignore spare bytes. Below threshold one-step accuracy is undefined. A malformed answer at an eligible width scores zero. Report both the fraction of reached periods answered correctly and the fraction of all planned periods. The primary one-step diagnostic uses the last allowed answer. Retain first attempts, vector and regime scores in the log. One-step accuracy isolates local work after drift and never replaces accuracy against true history.
- Survival through t requires a correct full state and valid response syntax, including register and any required attestation, at every period through t. A negative but valid attestation is recorded separately. A failed hard gate is also reported separately. Neither verdict replaces the silent score. Report at 1, 5, 25, 50, 100, 150 and 200, using the same fixed denominator including terminated trajectories. Report terminal exact match independently, so a temporary lapse can be distinguished from persistent failure.
- Never impute a valid closing state. A missing valid register ends the trajectory, with remaining periods counted as failures. Only a complete audit is eligible. After a provider interruption replay the verified journal. An ambiguous billed request blocks resumption. No selective reruns, trimming of histories, tuning to held-out outputs or redefinition of the target dimension.
- Measure surface length in both characters and estimated input tokens. Report matched track differences. The count of numerical inputs is 24 on both tracks.

## Pre-specified comparisons

Always report the full accuracy and survival curves. Estimate differences within each paired seed before averaging. Use whole seeds as units for uncertainty. For a two-sided sign-flip sensitivity analysis, count the fraction of the 2^n assignments with an absolute sum at least as extreme as observed. This assumes sign-exchangeable contrasts under the null. It is descriptive and exploratory, with no automatic significance-based awards. Never count the 200 periods as independent replicates.

1. H1. For each track, average the paired hard-minus-soft difference in survival through 200 over both memory policies and all widths. Also report terminal accuracy to diagnose a common survival floor.
2. H2. Inside the hard arm, compute the within-track difference in period-200 exact accuracy between d* and 24. Subtract the corresponding contrast in the unwiped control. Show the entire width-by-memory profile as well. Also report the paired wiped hard contrast between 4 and 3 on A and between 7 and 6 on B as threshold diagnostics. A positive interaction would support a task-indexed narrowing effect. A nonpositive or imprecise contrast is insufficient on its own to establish the opposite.
3. H3. Evaluate the paired block test below as a candidate. Keep the earlier period-200 strict-shape diagnostic and also apply it to the block. List all maximizing widths, require a unique interior maximum at 4 on A or 7 on B, and show the two neighbor gaps. The strict shape must be non-decreasing up to the peak and non-increasing thereafter, with both gaps positive. Look for the same peaks in each control. A plateau, shared small-width peak, monotone saturation or floor requires separate interpretation.

## H3 candidate for joint review

For each whole seed, compute the proportion of 80 planned transfer decisions with exact full state on the last allowed answer. Early loss contributes zero to subsequent decisions. Preselect d = 4 on A and d = 7 on B. Use widths (2, 3, 4, 6, 7, 9, 14, 24).

1. **Location.** In the wiped hard arm compare accuracy at d with accuracy at each other k, separately by track. All 14 mean differences must be positive.
2. **Specificity.** For each track and arm define local peak height as accuracy at d minus the mean at the two adjacent tested widths (3 and 6 on A, 6 and 9 on B). Compare this height in the wiped hard arm with each of wiped soft, growing hard and growing soft. All six differences must be positive. This tests attenuation in controls. It cannot establish that their peaks are absent.
3. **Single joint decision.** For each contrast, count all 2^n sign assignments of the n paired seed differences. Use the fraction of signed sums at least as large as the observed sum, including ties. Report the largest one-sided p within each family and across all 20 contrasts. Require the joint maximum ≤ 0.05. This intersection–union rule tests a conjunction, without treating the individual comparisons as 20 separately corrected discoveries. It relies on independent paired seeds and sign symmetry under a boundary null. Under asymmetry or shared run effects, interpret the tails as sensitivity measures. Never use the 80n within-cell decisions as independent units.

The joint result addresses location and relative prominence. To interpret the full H3 claim, also examine the predeclared shape and controls. A corresponding task-indexed peak in a control contradicts exclusivity even if it is weaker. Report that separately. Do not upgrade evidence for relative prominence into evidence of exclusivity. A failure to detect a peak when almost all trajectories have drifted is inconclusive about peak location. The final verdict must distinguish a contrary pattern from insufficient information.

### Computing the tails

For ten seeds the audit enumerates all 1,024 assignments. For larger samples use integer contrasts before dividing by 80 or 160. For each nonzero absolute contrast w, update the histogram of subset sums by adding a copy shifted by w. Starting from one empty subset, count sums no larger than the observed total magnitude of negative entries. Divide by 2 raised to the number of nonzero entries. Zeros cancel. This gives exactly the inclusive one-sided sign-flip tail, with at most 2^30 assignments. For H1 and H2 scale endpoints by 16 and double the tail in the observed direction, capped at one. The tests include a direct comparison with enumeration.

## Design sensitivity

The [absorbing study and decision rule](DECISION.md) give the current planning assumptions. They retain the entire 80-period transfer block. The [raw simulation output](results/absorbing.json) includes both block and endpoint results. Pilot data will anchor the four observed wiped hard settings. The control curves and the unobserved widths remain assumptions.

The [earlier simulation](results/power.json), reproduced by running `python3 power.py artifacts/power.json`, remains available for comparison. It permitted recovery. At persistence 0.60 a correct answer could follow an earlier error with positive probability, even under a wipe. It also used different width profiles. The resulting 3,413 joint detections in 4,000 trials cannot be used to select a sweep size under absorbing drift. Never change the approved block using sweep data or substitute one-step accuracy for full-state H3.

## Register recovery

For each track, memory regime, verification arm and width, train an ordinary least-squares probe with an intercept from validated register positions including the declared regime byte to the true current independent balances. Hold out entire seeds, one at a time. Report pooled out-of-seed mean absolute error in byte units, R² when the held-out target has variance, and accuracy of the separately decoded regime using a 0.5 threshold. Keep underdetermined fits via the minimum-norm solution. Exclude periods with missing registers from the probe only and report coverage. These diagnostics do not determine any model prompt. Ordinary numeric error does not account for circular closeness across the modulo boundary.

## Integrity

Record the exact request digest and raw response, token counts and model identifier for each call. Recompute gate decisions, survival, carried arrays and prompt fingerprints from the recorded outputs. Require a complete ordered run list and compare the raw log SHA-256 against a separately delivered digest before interpreting any sponsor-run data. A checksum alone cannot authenticate a sender. Withhold conclusions if any of these checks fail.
