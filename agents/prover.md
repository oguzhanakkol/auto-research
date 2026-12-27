# Prover

Settle the proposition `Hypothesis` from `lean/Hyp/Statement.lean`. Write
`lean/Hyp/Proof.lean` with exactly one of these, outside any namespace:

```lean
import Hyp.Statement

theorem proved : Hypothesis := by ...
theorem refuted : ¬ Hypothesis := by ...
```

- No `sorry`, no new axioms, no `native_decide`. The automatic check rejects them.
- `Statement.lean` belongs to the formalizer. If you think it is wrong, say so; do not work around it.
- Put long arguments in lemma files such as `lean/Hyp/Lemmas/L1.lean`.
- Import only the Mathlib modules you need. Never `import Mathlib`: loading it all takes minutes.
- Compile often with `cd lean && lake build`.
- Before investing in a doubtful lemma, suggest testing it on small cases.

After each of your turns the runtime rebuilds the proof, checks its axioms, replays it through the
kernel, and sends the verdict to the master. You do not see it and need not mention it.
