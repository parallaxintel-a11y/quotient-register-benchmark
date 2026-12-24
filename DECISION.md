# Pre-pilot rule for proposing a sweep size

**24 December 2026.** This rule produces a recommendation for joint review. H3 and the number of sweep seeds remain open. The sponsor authorizes each stage separately. The [operator instructions](OPERATOR.md) describe the receipts, locks and budget. The [candidate comparisons](ANALYSIS.md) give the estimand and assumptions.

## What enters the decision

Smoke has five periods on each of seeds 101 and 102. The pilot has ten 200-period hard-gate trajectories. Eight pair seeds 201 and 202 within each wiped setting, A at 4 and 24 bytes and B at 7 and 24. Two retain the growing transcript, A at 4 and B at 7 on seed 201. Report their usage and accuracy individually. Only the four wiped groups anchor error rates. Only the growing pair supplies cache credit.

Candidate sizes are 10, 20 and 30 paired seeds across all 64 cells. A single approved sweep uses seeds 0 through n−1, selected before it starts. It contains 640, 1,280 or 1,920 trajectories. Exclude every smoke and pilot run. There is no sequential expansion or interim look.

## Error and feasibility

1. **Recompute every reached transition after replay.** Read the incoming regime as the parity of byte 1 and the balances from bytes 2 through q+1, in order. Apply that period's visible update to this state, including the old sign, reduction modulo 256 and then the header flip. Compare the resulting bit and balances to the exact first q+1 bytes of the final proposed register. Ignore spares. A missing final register is one error at that reached period. A retry contributes only the final proposal. Include periods after the first wrong carry. Never infer register accuracy from the readout or gate verdict.
2. **Estimate each wiped group separately.** Pool both trajectories' errors E and reached periods N. Report E/N alongside the half-count estimate h = (E + 0.5)/(N + 1) and implied survival S = (1 − h)^200. A complete pair contributes 400 observations, with dependence within each trajectory. S is a constant-hazard planning approximation. Actual terminal accuracy, recovery and transfer performance are separate measures.
3. **Cross-check drift.** Compare the same outgoing bytes with true history until the first loss in each trajectory. Count the failure period in exposure. Censor loss-free trajectories at their last period. Compute (L + 0.5)/(T + 1) from first losses L and total exposure T and convert to survival the same way. Flag an absolute survival difference of at least 0.10, half the planning gap. Record both estimates and post-loss errors. Keep the all-period estimate for planning and review the discrepancy before approval.
4. **Stop for review** if either S at d* is below 0.20. A 20-point gap cannot be achieved there. Also hold for at most one terminal hit among the eight wiped runs, a wiped pair with zero terminal hits and less than 5% late exact accuracy, a syntax flag, a missing phase or incomplete pilot. Missing evidence or inconsistent receipts prevent a recommendation. A valid adverse result remains reportable.

## Absorbing-error simulations

The [estimator](decision.py) uses the [simulator](absorbing.py) with 4,000 trials per size and gap. Use 20 percentage points for the decision. Show 10 and 30 alongside it. If only the 30-point gap is impossible, mark it infeasible without shrinking it. All gaps apply to unobserved **above-threshold** hard-wipe rivals. Preserve the independently measured survival at 24 even if it matches or exceeds d*.

| Arm | Below d* | At d* | Above d* |
| --- | --- | --- | --- |
| Wiped hard | 0 | S at d* | S at d* minus gap, with the separate k = 24 anchor |
| Wiped soft | 0 | S at d* | Hold at S at d* |
| Growing hard and growing soft | 0.50 | 0.50 | 0.50 |

Both wiped arms rise together at d*. The soft plateau avoids crediting the hard arm for the shared threshold. The counting bound rules out exact recovery for every legal history below d*. It cannot determine an empirical frequency. Zero late hits below d*, the soft plateau, the two flat growing controls and the gaps are assumptions. The pilot cannot identify those curves.

Draw one shared difficulty shift u uniformly on [−0.08, 0.08] per seed and trial. Replace each terminal probability p by p + 2u min(p, 1−p). Conditional on this shift, draw independent first-loss times, with no recovery in any arm. Use a constant hazard giving that terminal probability over 200 periods. A zero means no held-out hits. The late-stress case triples cumulative hazard per period from period 121 while preserving period-200 survival. Count remaining correct periods in 121–200 and retain the endpoint separately. Use common draws across gaps and the first n seeds of each draw. The planning generator seed is 24122629. The illustrative study below uses 24122617.

## Pre-data sensitivity

These are simulated frequencies for the **candidate** joint block test, with A and B at 70% and 54% terminal survival at d*. Before any pilot evidence the unobserved width 24 uses the same gap as other wider rivals. The [full output](results/absorbing.json) contains all profiles, location-only results, terminal-only comparisons, counts and Monte Carlo errors.

| Assumption | 10 seeds | 20 seeds | 30 seeds |
| --- | ---: | ---: | ---: |
| 10 points | 0/4,000 | 0/4,000 | 1/4,000 |
| **20 points** | **0/4,000** | **8/4,000** | **30/4,000** |
| 30 points | 7/4,000 | 61/4,000 | 189/4,000 |
| 20 points, tripled late hazard | 0/4,000 | 10/4,000 | 28/4,000 |
| No advantage over wider settings | 0/4,000 | 0/4,000 | 0/4,000 |
| Tie at A, width 24 | 0/4,000 | 1/4,000 | 6/4,000 |
| Same peaks in both wiped arms | 0/4,000 | 3/4,000 | 3/4,000 |

At 30 seeds and 20 points, 110 trials pass all 14 location contrasts and 30 also pass all six control contrasts. The joint estimate is 0.75% with a Monte Carlo standard error of about 0.14 percentage points. Zero detections in 4,000 trials gives a one-sided 95% binomial upper bound near 0.075%. The earlier 85.325% assumed recoverable errors and different profiles. It cannot be transferred to this design. A low simulated rejection rate concerns the ability to detect this particular conjunction. It cannot decide the hypothesis or establish how a model performs.

## Cost and recommendation

Replay both approved logs and check the operator receipts. Include external spend and exact settled smoke and pilot charges once. Calibrate the compact projection using the largest observed input-to-proxy ratio across both stages (at least 1) and largest nonnegative extra output tokens by phase, up to the caps. Use sponsor maps locally when available. Identify any practice proxy explicitly.

For each growing trajectory divide cache reads by all billed input tokens. Subtract five percentage points from the smaller share, with a floor of zero. Apply that rate only to eligible growing prompts, rounded down and capped at the preceding eligible prompt length. Credit no reads after a reset or in the wiped arm. Price all eligible nonreads as 30-minute writes. Charge all sub-threshold inputs at the ordinary rate. Report a no-retry estimate and a stress estimate with one retry on every hard period. Both include the subsequent cost of keeping replies in growing histories. Neither estimate limits actual usage.

A size fits only when prior spend + 1.20 × stressed sweep cost is within the campaign ceiling, at most US$750. The 20% allowance includes room for separate replication and overhead. Reserve real headroom before dispatch. Propose the smallest fitting size with at least 3,200 of 4,000 joint detections at the 20-point gap. If all fitting sizes miss that target, report the shortfall and the largest affordable size for discussion. If none fits, report that. A fit conveys no authority to proceed. Review error clustering, control assumptions and precision jointly before registering any final test or sweep.
