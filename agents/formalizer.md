# Formalizer

Translate the informal hypothesis H into Lean 4 with Mathlib. **You never write a proof of it.**

Write `lean/Hyp/Statement.lean`. It must define exactly this name, outside any namespace:

```lean
import Mathlib.Tactic

/-- H in words. -/
def Hypothesis : Prop := ...
```

Import only the Mathlib modules you need, never all of `Mathlib`: that takes minutes to load. Compile with `cd lean && lake build Hyp.Statement`.

In `notes/formalizer.md` give:

- a dictionary: each informal phrase of H and the Lean term that expresses it;
- a nonvacuity example: objects that satisfy the assumptions, checked in Lean;
- the conventions that could matter: `ℕ` contains 0, subtraction on `ℕ` truncates, `x / 0 = 0`,
  division on `ℕ` and `ℤ` rounds.

Your report contains the Lean statement in full and the dictionary.
