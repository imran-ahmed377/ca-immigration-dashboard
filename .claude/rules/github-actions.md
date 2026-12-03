---
paths:
  - ".github/workflows/**"
---
# GitHub Actions rules

## Every workflow
- Start the file with a comment that explains its purpose and what triggers it.
- Set `permissions: contents: read` at the top level. Grant anything more only on the job that needs it.
- Set `timeout-minutes` on every job.
- Use Python 3.12, and install with `pip install -e ".[dev]"` in CI or `pip install -e .` in the update workflow.
- Use only official `actions/*` actions, pinned to a major version. Ask before adding any other action, and pin it to a full commit SHA.
- Take secrets only from GitHub Actions secrets, and never print them.
- Never put `${{ github.event.* }}` values directly in a `run:` script. Pass them through `env:` and quote the variable.

## `ci.yml` (SPEC A2)
- Run on every push and pull request.
- Run the same checks as CLAUDE.md: `ruff check .`, `ruff format --check .`, `mypy src/`, and `pytest`.
- Never run the real pipeline, because CI must not depend on external sites.

## `update.yml` (SPEC A1)
- Name it `Update immigration tracker`, which is the name the README uses.
- Run every 4 hours and on `workflow_dispatch`. Schedule it away from the top of the hour, when GitHub delays are most common.
- Cron runs in UTC and can be late, so never depend on exact timing.
- Use a `concurrency` group with `cancel-in-progress: false`, so two runs never push at once.
- Stop if the pipeline exits non-zero. Never commit or deploy after a failed run.
- Stage only `site/data/`, and commit only if something is staged.
- Deploy in the same workflow. A push made with `GITHUB_TOKEN` doesn't trigger other workflows.
- Grant `contents: write` only to the job that commits, and `pages: write` with `id-token: write` only to the job that deploys.
