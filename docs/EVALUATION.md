# Local-model evaluation protocol

`main` is always the clean Quarry baseline. Every local model gets its own
`playground/<model-name>-<specs>` branch; the GitHub Actions workflow
`.github/workflows/evaluate-playground.yml` inspects that branch and opens a PR from
`eval/<model-name>-<specs>` into `main` containing the evaluation report.

## Flow

```text
main (clean baseline)
  └── playground/<model-name>-<specs>       <- local agent makes changes here
        │ local submit script signs commit SHA with EVAL_SIGNING_KEY (HMAC-SHA256)
        │ git push
        v
  GitHub Actions: evaluate-playground.yml
        │ verifies .eval-attestation.json HMAC against repo secret
        │ static checks only (bash -n, python -m compileall, diff metrics)
        │ renders docs/EVAL_REPORT_TEMPLATE.md
        v
  eval/<model-name>-<specs>  --PR-->  main   (evaluation/report.md, metrics.json, diff.patch)
```

## One-time setup

1. Generate a shared secret and store it as a GitHub Actions secret named
   **`EVAL_SIGNING_KEY`** (Settings → Secrets and variables → Actions → New repository secret):
   ```powershell
   -join ((48..57) + (97..102) | Get-Random -Count 32 | ForEach-Object {[char]$_})
   ```
2. Set the same value in your local environment:
   ```powershell
   [Environment]::SetEnvironmentVariable('EVAL_SIGNING_KEY', '<your-secret>', 'User')
   ```
3. (Recommended) In Settings → Branches, add a rule requiring PRs for `main` so
   `playground/**` branches cannot be merged directly.

## Running a benchmark

1. Start from `main` and create your playground branch (or let the submit script do it):
   ```powershell
   git checkout main
   git pull
   ```
2. Point Pi / OpenCode / your harness at `C:\Users\pc\quarry-playground`, give it a task
   from `docs/TASKS.md`, and let it edit files.
3. Submit and trigger the workflow:
   ```powershell
   .\scripts\local\submit-playground.ps1 -ModelName qwen2.5-coder-7b -Specs Q4_K_M-16k
   ```
   Or from WSL:
   ```bash
   EVAL_SIGNING_KEY=... ./scripts/local/submit-playground.sh qwen2.5-coder-7b Q4_K_M-16k
   ```
4. The workflow creates `eval/qwen2.5-coder-7b-Q4_K_M-16k` from `main` with only the
   evaluation artifacts and opens a PR to `main`. Review `evaluation/report.md` and fill
   in the manual checklist.

## Why HMAC attestation instead of key exchange

The workflow never sends a signing key back. A symmetric secret shared between your local
machine and GitHub Actions lets the local script attest "this exact commit SHA came from my
machine" and lets the workflow verify it. If an attacker could read `EVAL_SIGNING_KEY` they
could forge attestations anyway, so transmitting a key from a workflow adds complexity
without adding trust.

## Safety and limits

- The workflow **never executes** code from `playground/**`. It only parses shell syntax
  (`bash -n`) and compiles Python to bytecode (`python -m compileall`), so a deliberately
  buggy or hostile playground branch cannot run with `GITHUB_TOKEN` write permissions.
- Attestation status can be `verified`, `failed`, or `not-configured` (if no secret is set).
  A failed attestation still produces a report so you can inspect it, but is clearly marked.
- This v1 measures diff shape and syntax validity; qualitative scoring stays in the PR
  checklist. Extending it with more checks (e.g. AST complexity, lint, or rubric matching)
  is straightforward in the `Collect diff metrics` step.
