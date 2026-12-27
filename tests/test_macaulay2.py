"""The rank stratification that the macaulay2 agent starts from, on cases with known answers."""

import re
import shutil
import subprocess
from pathlib import Path

import pytest

FOLDER = Path(__file__).parents[1] / "template/macaulay2"


@pytest.mark.skipif(not shutil.which("M2"), reason="Macaulay2 is not installed")
@pytest.mark.parametrize("phi, strata", [  # strata: {rank: dimension}
    ("genericMatrix(QQ[z_1..z_9], 3, 3)", {0: 0, 1: 5, 2: 8, 3: 9}),
    ("(S = QQ[x,y]; matrix{{x,0},{0,x*y}})", {0: 1, 1: 1, 2: 2}),
    ("(S = QQ[x,y]/(x*y); matrix{{x}})", {0: 1, 1: 1}),
    ("(S = QQ[x,y]; matrix{{x^2}})", {0: 1, 1: 2}),
    ("id_((QQ[x,y])^2)", {2: 2}),
    ("(S = QQ[x,y]; map(S^2, S^3, 0))", {0: 2}),
])
def test_rank_strata(tmp_path, phi, strata):
    script = tmp_path / "case.m2"
    script.write_text(f'alarm 60\nload "strata.m2"\nprintStrata {phi}\n')
    done = subprocess.run(["M2", "--script", script], cwd=FOLDER, capture_output=True, text=True)
    found = re.findall(r"rank (\d+):.*dimension (\d+)", done.stdout)
    assert {int(r): int(d) for r, d in found} == strata, done.stderr
