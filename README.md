<p align="center"><img src="src/autoresearch/web/avatar.svg" width="160" alt="A pixel art robot with a blackboard face and a doctoral cap"></p>

<h1 align="center">auto-research</h1>

<p align="center">
  <a href="https://lean-lang.org"><img src="https://img.shields.io/badge/Lean-4.36.0-1f5b4c?style=flat-square&amp;labelColor=23395b" alt="Lean 4.36.0"></a>
  <a href="https://github.com/leanprover-community/mathlib4"><img src="https://img.shields.io/badge/Mathlib-4.36.0-1f5b4c?style=flat-square&amp;labelColor=23395b" alt="Mathlib 4.36.0"></a>
  <a href="https://macaulay2.com"><img src="https://img.shields.io/badge/Macaulay2-1.26.06-1f5b4c?style=flat-square&amp;labelColor=23395b" alt="Macaulay2 1.26.06"></a>
  <a href="https://www.python.org"><img src="https://img.shields.io/badge/Python-%E2%89%A5%203.11-f2b134?style=flat-square&amp;labelColor=23395b&amp;logo=python&amp;logoColor=fff8e7" alt="Python ≥ 3.11"></a>
  <a href="https://code.claude.com"><img src="https://img.shields.io/badge/Claude%20Code-2.1.358-d8432f?style=flat-square&amp;labelColor=23395b&amp;logo=claude&amp;logoColor=fff8e7" alt="Claude Code 2.1.358"></a>
  <a href="https://developers.openai.com/codex/cli"><img src="https://img.shields.io/badge/Codex%20CLI-0.180.0-d8432f?style=flat-square&amp;labelColor=23395b" alt="Codex CLI 0.180.0"></a>
  <a href="https://www.latex-project.org"><img src="https://img.shields.io/badge/LaTeX-latexmk-f2b134?style=flat-square&amp;labelColor=23395b&amp;logo=latex&amp;logoColor=fff8e7" alt="LaTeX latexmk"></a>
</p>

An experimental agentic research&proof framework that tries to settle a mathematical hypothesis, with [Lean](https://lean-lang.org)
as the judge. An early prototype for the M-BatON study group (https://baton.oakkol.com/).

For simplicity (we are aware that this could be done in better and more efficient way but we kept it this way because its much more manageable and suits our needs) user talks to one agent, the master. It plans the work and directs the others:

<p align="center"><img src="docs/demo.png" width="900" alt="The web page: the team of pixel art agents around the master on the left, their conversation with rendered formulas on the right"></p>

To overcome the AI hallucinating issue at the end Lean checks the proof, and user confirm that the Lean statement says what he/she meant.

## Install

Works on macOS, Linux (preferred) and Windows. You need about 10 GB of free disk space, mostly for Lean's library Mathlib.

### Windows only: get Ubuntu

The agents' sandbox needs Linux, which Windows can run inside itself with
[WSL2](https://learn.microsoft.com/windows/wsl/install) (Windows 11, or Windows 10 version 2004 or later).

1. Right-click PowerShell, choose **Run as administrator**, and enter `wsl --install`.
2. Restart the computer. Open **Ubuntu** from the Start menu and choose a user name and password.
3. In that Ubuntu window, enter:

   ```sh
   sudo apt update && sudo apt install -y git curl
   cd ~
   ```

From here on, type every command in the Ubuntu window and follow the **Ubuntu** column below. Keep the
project in your Ubuntu home folder (`~`), not under `/mnt/c`, where Lean is very slow. The web page
opens in your normal Windows browser. To see your files in Windows Explorer, enter `explorer.exe .`

### The tools

| tool | what for | macOS ([Homebrew](https://brew.sh)) | Ubuntu (also on Windows) |
| --- | --- | --- | --- |
| [uv](https://docs.astral.sh/uv/) | runs this package, installs Python | `brew install uv` | `curl -LsSf https://astral.sh/uv/install.sh \| sh` |
| [Lean](https://lean-lang.org/install/) (elan) | checks proofs | `curl -sSf https://elan.lean-lang.org/elan-init.sh \| sh` | the same |
| [Claude Code](https://code.claude.com) | runs the agents | `curl -fsSL https://claude.ai/install.sh \| bash` | the same, and `sudo apt install bubblewrap socat` for its sandbox |
| [Macaulay2](https://macaulay2.com) | algebraic geometry | `brew install macaulay2/tap/macaulay2` | `sudo apt install macaulay2` |
| LaTeX | writes the paper | `brew install --cask mactex-no-gui` | `sudo apt install latexmk texlive-latex-extra texlive-science lmodern` |

[Codex](https://developers.openai.com/codex/cli) can replace Claude Code (soon to be implemented). Without Macaulay2 or LaTeX
the lab still runs, but the `macaulay2` agent or the `scribe` cannot do its job.

Open a new terminal afterwards, and log in once by starting `claude` (or with `codex login`).

On Ubuntu 24.04 or later, if agents report that `bwrap` or the sandbox cannot start, follow
[these steps](https://code.claude.com/docs/en/sandbox-troubleshooting#add-an-apparmor-profile-for-bubblewrap).

### This package

```sh
git clone https://github.com/oguzhanakkol/auto-research.git
cd auto-research
uv sync
```

### Mathlib

Once, and shared by all runs. The first command downloads several GB.

```sh
cd template/lean
lake exe cache get
lake build Mathlib    # needed even after the download: it writes files the agents cannot
cd ../..
```

### Check

```sh
uv run pytest         # takes a few minutes
```

## Use

```sh
uv run lab serve                    # web page on http://localhost:8000
```

Press **New run**, write your hypothesis and follow the team. When the master needs you, it jumps and
the message box turns amber. A message to the master interrupts it, so you can change direction at any
time. Try the hypotheses in `examples/` first: their answers are known.

Or stay in the terminal:

```sh
uv run lab run examples/euler.md    # start (add --backend codex to use Codex)
uv run lab runs                     # list all runs
uv run lab resume <run>             # continue one
uv run lab delete <run>             # delete one with all its files
```

A run makes many model calls on your account. `max_turns` in `lab.yaml` limits them. The cost on the page
is at API prices, not what you pay on a subscription; `≥` means that part of it is unknown.

## Change the team

| file | content |
| --- | --- |
| `lab.yaml` | Claude or Codex, and limits |
| `agents/<name>.yaml` | role, model, tools, files the agent may write, character, color |
| `agents/<name>.md` | its instructions |
| `agents/RULES.md` | rules for all agents |
| `template/` | the folder every run starts from |
| `checks/` | the automatic proof check |
| `src/autoresearch/` | the program: engine, terminal and web page |

To add an agent, add its `.yaml` and `.md` files and restart. Characters are drawn in
`src/autoresearch/web/characters.js`. An optional `check:` line in the YAML names a command that judges
the agent's work after each turn, as `checks/lean_proof.py` does for the prover.

## Good to know

- Only *proved in Lean* means proved. Everything else is evidence. Compare the statement printed by the
  proof check with the one you confirmed.
- Agents work in a sandbox, but the proof check compiles their Lean code outside it, and Lean code can
  run programs. Use a container or a separate account for hypotheses you don't trust.

