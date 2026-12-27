"""Accept a proof only if the Lean kernel does.

usage: lean_proof.py WORKSPACE

The agents' Hyp/*.lean files are rebuilt in a clean copy of template/lean, so nothing they did
to the build files matters. Then audit.lean checks the theorem's type and axioms, and
leanchecker (shipped with Lean) replays the proof through the kernel.
"""

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def lean(project: Path, *command: str) -> None:
    result = subprocess.run(["lake", *command], cwd=project, text=True,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    if result.returncode:
        sys.exit(f"`lake {' '.join(command)}` failed ({result.returncode}):\n{result.stdout}")
    if command[0] != "build" and result.stdout:
        print(result.stdout.strip())


def main(workspace: Path) -> None:
    template, sources = ROOT / "template/lean", workspace / "lean/Hyp"
    for name in ("Statement.lean", "Proof.lean"):
        if not (sources / name).is_file():
            sys.exit(f"lean/Hyp/{name} does not exist yet")
    with tempfile.TemporaryDirectory() as tmp:
        project = Path(tmp) / "lean"
        shutil.copytree(template, project, ignore=shutil.ignore_patterns(".lake", "Hyp"))
        shutil.copytree(sources, project / "Hyp")
        (project / ".lake").mkdir()
        (project / ".lake/packages").symlink_to(template / ".lake/packages")

        modules = [".".join(f.relative_to(project).with_suffix("").parts)
                   for f in sorted((project / "Hyp").rglob("*.lean"))]
        lean(project, "build")
        lean(project, "env", "lean", "--run", str(ROOT / "checks/audit.lean"))
        for module in modules:  # one at a time: Lean 4.36's leanchecker crashes on several
            lean(project, "env", "leanchecker", module)
    print(f"kernel replay passed for {', '.join(modules)}\n\nThe statement that was proved or refuted:")
    print((sources / "Statement.lean").read_text())


if __name__ == "__main__":
    main(Path(sys.argv[1]))
