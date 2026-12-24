# Analysis plan for sponsor review

24 December 2026 amendment. Freeze this file, generator, prompts, parsing rules, model, seed list, stopping policy and analysis code before the official run. The candidate uses one smoke test with different seeds followed by one locked sweep. Synthetic fixtures test the analysis. Their scores have no evidentiary value for the hypotheses.

## Unit and outcome definitions

Use seeds 0 to 9, paired across all 64 combinations of track, memory, verification and width. One run consists of 200 sequential decisions. The primary transfer point is the final decision, when the renderer changes to a previously unseen vocabulary supplied by the sponsor. The smoke test uses two separate runs, seeds 101 and 102 with five periods each, and a public practice vocabulary. The sponsor reviews floor performance and recalibrated cost before approving a sweep.

- Full-state exact match requires a valid scored answer with all three closes on A or all six on B and the regime bit correct. Report exact balance-vector match and regime accuracy separately. An invalid scored answer fails all three measures. A subsequent malformed register or invalid self-check does not erase an observed readout score. The final allowed attempt determines the main score. Also report first attempts, syntax failures, retry counts and negative self-attestations separately. The attestation value does not replace the external score.
- Survival through t requires a correct full state and valid response syntax, including register and any required attestation, at every period through t. A negative but valid attestation is recorded separately. A failed hard gate is also reported separately. Neither verdict replaces the silent score. Report at 1, 5, 25, 50, 100, 150 and 200, using the same fixed denominator including terminated trajectories. Report terminal exact match independently, so a temporary lapse can be distinguished from persistent failure.
- Never impute a valid closing state. A missing valid register ends the trajectory, with remaining periods counted as failures. Only a complete audit is eligible. After a provider interruption replay the verified journal. An ambiguous billed request blocks resumption. No selective reruns, trimming of histories, tuning to held-out outputs or redefinition of the target dimension.
- Measure surface length in both characters and estimated input tokens. Report matched track differences. The count of numerical inputs is 24 on both tracks.

## Pre-specified comparisons

Always report the full accuracy and survival curves. Estimate differences within each paired seed before averaging. Use the ten seeds as the units for uncertainty. For a two-sided sign-flip sensitivity analysis, enumerate the 1,024 sign vectors and count absolute sums at least as extreme as the observed absolute sum. This assumes sign-exchangeable contrasts under the null. It is descriptive and exploratory, with no automatic significance-based awards. Never count the 200 periods as independent replicates.

1. H1. For each track, average the paired hard-minus-soft difference in survival through 200 over both memory policies and all widths. Also report terminal accuracy to diagnose a common survival floor.
2. H2. Inside the hard arm, compute the within-track difference in exact transfer accuracy between d* and 24. Subtract the corresponding contrast in the unwiped control. Show the entire width-by-memory profile as well. Also report the paired wiped hard contrast between 4 and 3 on A and between 7 and 6 on B as threshold diagnostics. A positive interaction would support a task-indexed narrowing effect. A nonpositive or imprecise contrast is insufficient on its own to establish the opposite.
3. H3. List every maximizing width in each of the eight track × memory × gate profiles. A candidate peak must be unique, interior, and exceed both neighbors. Report the two one-sided neighbor gaps at d*. Require non-decreasing accuracy to the peak and non-increasing accuracy beyond it. A pattern consistent with the full prediction needs the specified shape at 4 and 7 respectively in the wiped hard arm, without those same task-indexed peaks in the controls. A tie, plateau or floor cannot identify a sharp peak. Compare against a common interior peak and monotone saturation. Do not turn a ten-seed descriptive pattern into a definitive causal verdict.

## Register recovery

For each track, memory regime, verification arm and width, train an ordinary least-squares probe with an intercept from validated register positions including the declared regime byte to the true current independent balances. Hold out entire seeds, one at a time. Report pooled out-of-seed mean absolute error in byte units, R² when the held-out target has variance, and accuracy of the separately decoded regime using a 0.5 threshold. Keep underdetermined fits via the minimum-norm solution. Exclude periods with missing registers from the probe only and report coverage. These diagnostics do not determine any model prompt. Ordinary numeric error does not account for circular closeness across the modulo boundary.

## Integrity

Record the exact request digest and raw response, token counts and model identifier for each call. Recompute gate decisions, survival, carried arrays and prompt fingerprints from the recorded outputs. Require a complete ordered run list and compare the raw log SHA-256 against a separately delivered digest before interpreting any sponsor-run data. A checksum alone cannot authenticate a sender. Withhold conclusions if any of these checks fail.
