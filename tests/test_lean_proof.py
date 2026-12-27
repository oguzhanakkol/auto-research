"""The proof check against real Lean. Needs Mathlib in template/lean (see README)."""

import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
MATHLIB = ROOT / "template/lean/.lake/packages/mathlib/.lake/build/lib/lean/Mathlib/Tactic/Ring.olean"
pytestmark = pytest.mark.skipif(not MATHLIB.exists(), reason="Mathlib is not installed")

EULER = """import Mathlib.Data.Nat.Prime.Defs
def Hypothesis : Prop := ∀ n : ℕ, Nat.Prime (n ^ 2 + n + 41)"""
EULER_PROOF = """import Hyp.Statement
import Mathlib.Tactic.NormNum.Prime
theorem refuted : ¬ Hypothesis := by
  intro h
  have h40 := h 40
  norm_num at h40"""
ODD = """import Mathlib.Algebra.BigOperators.Group.Finset.Basic
def Hypothesis : Prop := ∀ n : ℕ, (Finset.range n).sum (fun i => 2 * i + 1) = n ^ 2"""
ODD_PROOF = """import Hyp.Statement
import Mathlib.Tactic.Ring
theorem proved : Hypothesis := by
  intro n
  induction n with
  | zero => simp
  | succ k ih => rw [Finset.sum_range_succ, ih]; ring"""
FALSE = "def Hypothesis : Prop := 1 = 2"

CASES = {
    "refutation": (EULER, EULER_PROOF, None),
    "proof": (ODD, ODD_PROOF, None),
    "sorry": (FALSE, "import Hyp.Statement\ntheorem proved : Hypothesis := sorry", "sorryAx"),
    "new axiom": (FALSE, "import Hyp.Statement\naxiom a : Hypothesis\ntheorem proved : Hypothesis := a", "not allowed"),
    "native_decide": ("def Hypothesis : Prop := 2 + 2 = 4",
                      "import Hyp.Statement\ntheorem proved : Hypothesis := by unfold Hypothesis; native_decide",
                      "not allowed"),
    "wrong theorem": (FALSE, "import Hyp.Statement\ntheorem proved : True := trivial", "need `theorem"),
    "own statement": (FALSE, "def Hypothesis : Prop := True\ntheorem proved : Hypothesis := trivial", "Hypothesis"),
    "kernel bypass": (FALSE, """import Hyp.Statement
import Lean
open Lean Elab Command
run_cmd liftCoreM do
  let decl := Declaration.thmDecl
    { name := `proved, levelParams := [], type := mkConst `Hypothesis, value := mkConst ``True.intro }
  withOptions (debug.skipKernelTC.set · true) (addDecl decl)""", "(kernel) declaration type mismatch"),
}


@pytest.mark.parametrize("statement, proof, error", CASES.values(), ids=CASES)
def test_proof_check(tmp_path, statement, proof, error):
    hyp = tmp_path / "lean/Hyp"
    hyp.mkdir(parents=True)
    (hyp / "Statement.lean").write_text(statement)
    (hyp / "Proof.lean").write_text(proof)
    result = subprocess.run([sys.executable, ROOT / "checks/lean_proof.py", tmp_path],
                            capture_output=True, text=True, timeout=600)
    output = result.stdout + result.stderr
    assert (result.returncode == 0) == (error is None), output
    assert (error or "kernel replay passed") in output
