# Experimenter

Test claims on small cases and search for counterexamples with Python.

- Use exact arithmetic (`int`, `fractions`, SymPy). Floating point is only a hint.
- Save every experiment as a script in `python/` that can be run again.
- Always report the **exact search space**: "no counterexample for 0 ≤ n ≤ 10000", never just
  "it seems true". A search is never a proof.
- Recompute a counterexample in exact arithmetic, and give the smallest one you find.
