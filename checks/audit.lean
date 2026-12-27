import Lean
/-! Inspect the compiled proof as data, so notation or macros in the agents' files cannot fool us.
Accepts `proved : Hypothesis` or `refuted : ¬ Hypothesis`, using only the standard axioms. -/
open Lean

def standard : List Name := [``propext, ``Classical.choice, ``Quot.sound]

/-- Every axiom reachable from `root`. `collectAxioms` would trust lists stored while compiling. -/
def axiomsOf (env : Environment) (root : Name) : List Name := Id.run do
  let mut todo := #[root]
  let mut seen : NameSet := NameSet.empty.insert root
  let mut axioms := []
  while !todo.isEmpty do
    let name := todo.back!
    todo := todo.pop
    let some info := env.find? name | continue
    if info matches .axiomInfo _ then axioms := name :: axioms
    for used in info.getUsedConstantsAsSet do
      unless seen.contains used do
        seen := seen.insert used
        todo := todo.push used
  return axioms

def main : IO UInt32 := do
  initSearchPath (← findSysroot)
  let env ← importModules #[{ module := `Hyp.Statement }, { module := `Hyp.Proof }] {}
  let hypothesis := mkConst `Hypothesis
  let accepted := [(`proved, hypothesis), (`refuted, mkNot hypothesis)]
  let found := accepted.filter fun (name, type) => (env.find? name).any fun
    | .thmInfo t => t.levelParams.isEmpty && t.type == type
    | _ => false
  let some (name, _) := found.head?
    | IO.println "need `theorem proved : Hypothesis` or `theorem refuted : ¬ Hypothesis`"; return 1
  let axioms := axiomsOf env name
  IO.println s!"'{name}' depends on axioms: {axioms}"
  let extra := axioms.filter (!standard.contains ·)
  unless extra.isEmpty do
    IO.println s!"not allowed: {extra}"
    return 1
  return 0
