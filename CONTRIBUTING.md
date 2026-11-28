# Contributing to GhostHands

## Team workflow

- Default branches: `main` (stable), `develop` (integration).
- Never push directly to `main`.
- Create a feature branch from `develop`: `feature/<name>` or `milestone/<name>`.
- Open a Pull Request to `develop`. Merge `develop` -> `main` only for stable milestones/releases.

## Branch names

- `feature/ai-planner`
- `feature/windows-control`
- `feature/screen-perception`
- `feature/dsa-engine`
- `feature/verification`
- `feature/ui`
- `feature/testing`
- `milestone/m1-notepad-demo`

## Commit convention

Use conventional commits:

- `feat: ...` new feature
- `fix: ...` bug fix
- `test: ...` tests
- `docs: ...` documentation
- `chore: ...` maintenance
- `refactor: ...` internal refactor

Rules:
- One logical change per commit.
- No empty commits.
- No fabricated/backdated history.
- No force-push to shared branches.

## Local setup

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
pip install -r requirements-dev.txt
copy .env.example .env
```

## Quality checks

```bash
python -m pytest tests/ -v
ruff check .
ruff format .
```

## Safety rules for code

- Never execute arbitrary code produced by an LLM.
- Validate every action before execution.
- Do not log secrets/tokens/passwords.
- Mock desktop interactions in unit tests.
- Add confirmation gates for destructive actions.

## Ownership

See `docs/TEAM_WORK_ASSIGNMENT.md`. Owner handles AI + DSA. Teammate 3 does not implement DSA.
