# State dimension and proposed verification rule

The [24 December amendment](https://lodgeit.org/bounties/bounty-17-quotient-register-benchmark/#wire-contract-amendment) defines the observation and storage alphabets. This proof concerns exact prediction on the task domain after a hard wipe. The gate below is a proposal for sponsor publication before any official run.

## Independent coordinates

A period contains 24 signed posting amounts, one per entity, grouped into q pools of equal size. Track A has q = 3 and Track B has q = 6. Pool order is fixed by the current legend. The task starts at zero. Let c be the q balances in the ring of integers modulo 256, b a bit, D the vector of sums in the current document, and f its keep/flip instruction. Define

    c'[j] = c[j] + (1 − 2b) D[j]   (mod 256)
    b'    = b XOR f

The requested output is the entire pair (c′, b′). All operands are integers. The old regime selects the sign. The header is applied after the postings.

**Reachability.** Fix any desired vector v and bit e. At zero, choose one entity in each pool and post the representative of its desired balance in −128 through 127. Set every other posting to zero and choose f = e. This one document reaches (v,e). The signed-byte component of the sampling law gives every such posting positive support. Labels and order may be held fixed. A permutation within a pool does not change its sum. Repeating zero/keep documents can move the construction to any positive horizon. The bound describes the domain of legal documents, not just the ten selected pseudorandom traces.

**No redundant balance.** Holding all other coordinates and the bit fixed, the construction can change a single balance to any of 256 values. In particular, even the *total* may vary freely. No identity determines a missing balance from the other balances and regime. The gate below carries information about that total inside the counted bytes. There is no external total or fixed zero-sum constraint.

**Future observability and regime.** Append the very same zero/keep document to every constructed prefix. The next answer reveals all q balances and the bit. In fact every fixed document acts bijectively. Recover b from b′ XOR f and subtract its signed D to recover c. Two prefixes with equal balances and opposite bits admit identical future documents of arbitrary length. Their regime difference persists under every common suffix. Posting one unit subsequently makes even their numerical balances disagree. No later document sequence determines the incoming bit. Document generation is exogenous and never conditioned on answers or state. Public seeds specify replication samples and are absent from model inputs. The theorem gives no distributional guarantee against memorization of a finite sample.

## Lower and upper bounds

There are exactly 2 × 256^q reachable states. An exact predictor must separate all these prefixes after the wipe because a common next document distinguishes them. A canonical k-byte register has at most 256^k distinct messages, even if unrestricted packing were possible.

| Track | States | Bits in q slots | Required bits | Minimum k | Tested below |
| --- | ---: | ---: | ---: | ---: | ---: |
| A | 2^25 = 33,554,432 | 24 | 25 | 4 | 3 |
| B | 2^49 = 562,949,953,421,312 | 48 | 49 | 7 | 6 |

The representation [b,c₁,…,c_q] is sufficient. Append zeros at greater widths. It satisfies the gate in every period with a correct answer. The gap at q slots remains even if all eight bits in every byte could be used. Only canonical register text crosses a wipe. There is no surviving score, reason, transcript, branch, seed, call identifier, timestamp or counter. The bound applies to exact recovery on every prefix. Dropping trajectories cannot prove exact recovery. It does not predict the best empirical width, nor does it bound an unwiped transcript.

## Gate for publication before inference

Use the same storage instructions in both verification arms. The first byte carries the regime. The remaining bytes may hold model-chosen quantities whose sum represents the pool total modulo 256. This allows narrower registers to group pools. At all widths the verifier checks the same two projected coordinates. It receives only the incoming parsed register R, the visible current document, the model's parsed closes y and bit r, and its proposed next register U. Invalid syntax fails immediately.

1. Let h = R[0] mod 2. This specifies behavior even after an earlier valid byte but incorrect carry. Let T = sum(R[1:]) mod 256 and S be the sum of the 24 visible postings. Read f from the visible legend and header.
2. Check r = h XOR f and U[0] = r.
3. Check sum(y) = sum(U[1:]) = T + (1 − 2h) S modulo 256.
4. On the first failure, return only a fixed generic retry instruction. Permit one new readout and extraction for the same period, with the same incoming carry. Do not give a reason, correction or target. A pass ends the period silently. Log a second failure and stop retrying. Carry the final syntactically valid register even on semantic disagreement. If there is none, terminate this trajectory and count unattempted periods as failures. Do not recover a register from an earlier rejected attempt.

The gate checks parity and aggregate roll-forward. A compensating +1/−1 error, or an internally consistent trajectory starting from a wrong carry, can pass. A correct readout paired with the wrong register can fail. Both cases are explicit tests. The scorer separately compares to the true state after the attempt policy has finished. It cannot direct the gate. This design supplies a common storage convention to all arms. Interpret any comparison as the effect of verification under that convention, not discovery of a representation without hints.

**Accounting for feedback.** The first retry/no-retry branch conveys at most one raw bit. The last verdict is logged privately and never reported to the model. A parse failure can also change the next request, but is determined by the model's own text. For two histories with the same R, append the same document and couple the model's randomness. Their first outputs, gate arguments and verdicts coincide. If a retry occurs, its prompt and outputs coincide too. Thus feedback supplies zero additional distinguishing bits about the hidden prefix conditional on R, the document and the model's own outputs. No previous verdict crosses a wipe. The counting bound holds for final as well as first-attempt exact prediction. A comparison against a hidden oracle would invalidate this argument.

## Surface controls

Each document has eight single and eight double posting lines plus four adjacent exchange lines. For overlapping transpositions g and h, the two orders gh and hg differ, but g h h⁻¹ g⁻¹ is the identity since each transposition is self-inverse. Operations are interpreted within the ledger. The four-line block is closed before further postings. An inert reference label is part of the header. Entity permutations act within pools by three copies of S8 or six copies of S4. The pool sums are predictive invariants. They need not distinguish every group orbit.

Both tracks use the same amount vector, ordering, header, flip and loop positions for each seed and period. Each value is drawn uniformly from −128…127 with probability 1/256 and from −5…5 otherwise. Both tracks have 24 numerical inputs. The final period changes the aliases and opcode words according to a sponsor-supplied vocabulary with a decoding legend. The public surrogate uses disjoint labels. A genuine held-out map stays with the sponsor until release.
