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

The representation [b,c₁,…,c_q] is sufficient. Any valid byte can fill a spare position at greater widths. It satisfies the gate in every period with a correct answer. The gap at q slots remains even if all eight bits in every byte could be used. Only canonical register text crosses a wipe. There is no surviving score, reason, transcript, branch, seed, call identifier, timestamp or counter. The bound applies to exact recovery on every prefix. Dropping trajectories cannot prove exact recovery. It does not predict the best empirical width, nor does it bound an unwiped transcript.

## Gate for publication before inference

Use the same storage instructions in both arms. Number bytes starting at 1. Byte 1 carries the regime. At k ≥ q+1, bytes 2 through q+1 hold the balances in pool order. Any later bytes are free for the model to use within the byte and no-packing rules. At k < q+1 all available bytes after the first hold quantities that sum to the pool total modulo 256. This allows grouping pools. The checks below never compare individual balances with an oracle.

The gate receives the incoming parsed register R, the visible current document, the model's parsed closes y and bit r, and the proposed next register U. The readout parser fixes q at 3 or 6 for the track. A missing or invalid readout or register fails. Valid byte syntax is required even for spare bytes.

1. Let h = R[0] mod 2, m = min(k−1, q) and T = sum(R[1:1+m]) mod 256, using zero-based half-open slices. Let S be the sum of the 24 visible postings. Read f from the visible legend and header.
2. Check r = h XOR f and U[0] = r.
3. Require sum(y) = sum(U[1:1+m]) = T + (1 − 2h) S modulo 256. Bytes beyond q+1 in either register cannot affect the verdict. For example at q = 3 and k = 6, [0,1,2,3,255,43] contributes exactly 6.
4. A pass ends the period silently. On first failure provide only the fixed instruction “Check failed. Retry this period once. Report closes.” Allow one new readout and extraction with the same incoming register, visible document and preceding attempt. Reveal no reason, correction or target. Log any second failure privately. Carry the final syntactically valid register even on semantic disagreement. Without such a register, terminate and score all remaining periods as failures. Never resurrect an earlier rejected attempt.

A compensating +1/−1 error or a consistent trajectory that starts from a wrong carry can pass. A correct answer paired with the wrong register can fail. Tests cover both. After the decision, the silent scorer compares each readout with the true state. Where k ≥ q+1, it also advances the actual incoming q balances and the parity of byte 1 through that document, ignoring spare bytes. A retry uses exactly the same incoming state. Neither score can influence the gate. **The storage convention is supplied to both arms. The comparison tests verification and carriage of that invariant. It cannot establish independent discovery.**

**Accounting for feedback.** The first retry/no-retry branch conveys at most one raw bit. The last verdict is logged privately and never reported to the model. A parse failure can also change the next request, but is determined by the model's own text. For two histories with the same R, append the same document and couple the model's randomness. Their first outputs, gate arguments and verdicts coincide. If a retry occurs, its prompt and outputs coincide too. Thus feedback supplies zero additional distinguishing bits about the hidden prefix conditional on R, the document and the model's own outputs. No previous verdict crosses a wipe. The counting bound holds for final as well as first-attempt exact prediction. A comparison against a hidden oracle would invalidate this argument.

## Surface controls

Each document has eight single and eight double posting lines plus four adjacent exchange lines. For overlapping transpositions g and h, the two orders gh and hg differ, but g h h⁻¹ g⁻¹ is the identity since each transposition is self-inverse. Operations are interpreted within the ledger. The four-line block is closed before further postings. An inert reference label is part of the header. Entity permutations act within pools by three copies of S8 or six copies of S4. The pool sums are predictive invariants. They need not distinguish every group orbit.

Both tracks use the same amount vector, ordering, header, flip and loop positions for each seed and period. Each value is drawn uniformly from −128…127 with probability 1/256 and from −5…5 otherwise. Both tracks have 24 numerical inputs. The proposed transfer block changes the aliases and opcode words at every period from 121 to 200. Each fresh mapping comes with its own visible decoding legend. All conditions use the same mapping at a given period. Even a growing transcript has no prior occurrence of that mapping within the task. Such a transcript can still teach the *procedure* for reading legends. The analysis reports the first and last transfer decisions separately. Smoke, pilot and official symbols are disjoint. The sponsor controls the official bank until release.
