# A candidate ledger and its state bound

This candidate construction addresses the public [LodgeiT benchmark](https://www.lodgeit.org/bounties/bounty-17-quotient-register-benchmark/). It remains subject to review before preregistration. This proof concerns the abstract family. A finite seed list alone cannot establish minimality.

## Observable and update

Use 24 labelled posting amounts per period on six desks with four entities each. On A, adjacent desk pairs share a balance. On B each desk has a separate balance. This yields q = 3 and 6 independent numeric coordinates respectively. Entity relabellings within each balance pool act by a product of symmetric groups S8 or S4 respectively. Each factor contains overlapping transpositions that do not commute. Pool totals are invariant under these actions. We use a predictive state, without claiming that totals classify every orbit.

Let N = 1,999,999 and let wrap reduce a number modulo N to its unique signed representative in [−999999,999999]. This finite precision makes the entire numerical domain available to each aggregate without clipping any total. The use of modular arithmetic needs review. The continuous quantities in the brief are represented here in integer units. No real-valued unbounded memory is assumed.

The old state comprises q balances c and one regime b in {P,N}. The document contains a flip bit encoded by the header type and the 24 postings x. These are exogenous inputs. The header specifies an operation separately from the 24 posting amounts. Compute sector sums D from x. Use the old regime sign (+ for P, − for N). Each new balance is wrap(c[j] + sign(b) * D[j]). Flip the regime iff the header requests it. The target is the six desk closing balances and the new regime. Pooled desks report the same close. In both tracks the response also includes a separate positional list of exactly k slots.

Twelve to twenty ledger lines are allowed. The candidate emits 16 posting lines (eight pairs and eight singles) and four neutral swap lines. A block of transpositions g h h⁻¹ g⁻¹ acts as the identity. Reordering independent additive postings and relabelling identifiers within a pool leave D unchanged. The two tracks share numeric inputs, line counts, field widths and output shape. Report actual length and token differences. Equal dimensions alone do not imply equal difficulty.

## Upper and lower bound, before any experiment

By induction the q new balances and the new regime are sufficient for every next target. A fixed positional vector holds them in q + 1 slots. Additional slots can contain zero. Start from zeros and P. For each desired next state put its signed balance on one entity per pool, zero all others and choose the appropriate header. The declared task domain supports every such document. Thus all 2 × N^q states are reachable after one period.

A common next document with zero postings and no flip reads out the state injectively, including the regime. In fact every fixed update is bijective on states so the argument also holds for a common suffix with a final-only target. In a wiped run with no side channel, two distinct reachable states must leave different registers to guarantee exact prediction. Give a slot the generous alphabet of all N signed integers plus the two disjoint symbols. The number of q-slot strings is (N + 2)^q, which is strictly less than 2 × N^q for q = 3 and q = 6. Hence q slots cannot suffice even if an arbitrary encoding is allowed. The corresponding minima are four and seven. The slot alphabet, fixed length, carry-only rule and exact target matter.

The proof uses the full posting domain. The pseudo-random fixtures exercise a finite subset and do not witness every state.

This is a worst-case first-attempt state bound under a hard wipe. It does not bound the unwiped control, a distribution-specific score or the probability of success after feedback. For retries, retain only a generic failure flag within a period. If the gate checks exact closures, a retry after rejection could itself permit another guess. Do not infer the same bound for post-retry success. Evaluate first-attempt and final scores separately. A malformed register must never become extra storage. Reject it and use a single fixed in-alphabet fallback without carrying an error flag. The proposed fallback requires review against the official parser and protocol.

## Lock before running

Use 10 paired seeds on both tracks, two memory policies, two gates, widths 2, 4, 5, 6, 7, 9, 14, 24 and 200 periods. No infinite width. Inputs must be independent of the model outputs and common across the experimental arms. Hide the seed, mapping, scores, truth and all non-register history on wiped calls. The gate checks regime parity and algebraic roll-forward using the generator state. Permit at most one current-period re-extraction. The soft arm re-reads its own extraction and attests without the external gate. Do not trim the growing transcript.

Before freezing the experimental protocol, settle arithmetic, terminal OOD schedule, sampling law, fixed parser ABI and treatment of failures with LodgeiT. Freeze hypotheses, exact-match and survival definitions, seed-paired contrasts, the interaction, the probe for numeric coordinates and regime, uncertainty rules and tie handling before seeing any official logs. Record requested and returned model IDs, seeds, hashes and token counts. Preserve every refused or truncated response. Allow only declared transport retries. No tuning on results.
