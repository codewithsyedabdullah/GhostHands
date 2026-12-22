# GhostHands - Team Work Assignment

This file is the single source of truth for what each teammate owns.
Read it before opening your first branch.

## Team

| Person | GitHub | Role |
|---|---|---|
| **Owner (Syed Abdullah)** | `codewithsyedabdullah` | AI + DSA + Orchestration + Integration Lead (also handles owner-assigned work) |
| **Teammate 2** | `Naqiii-ii` | UI + Verification/Recovery + Storage/Config + Testing/CI/Docs support (no DSA) |
| **Teammate 3** | `abdullahjamil-l` | Desktop Automation & Perception |

> **Important assignment rule (project decision):**
> - **Owner does AI and DSA** (and any owner-assigned integration work).
> - **Teammate 2 does NOT do DSA implementation.**
> - Remaining non-AI/non-DSA work is split between **Teammate 2 and Teammate 3**.
> - The coding agent may implement code to assist, but ownership/milestones remain assigned this way for academic team tracking.

## How to work

1. **Never push to `main` directly.** Work on `feature/<name>` or `milestone/<name>` branch, open PR to `develop`.
2. **One milestone/feature per PR.** Keep PRs small and reviewable.
3. **Write tests.** Every new module needs tests where practical. Run `python -m pytest tests/ -v` before pushing.
4. **Mock desktop interactions in unit tests.** Tests must not control the real desktop.
5. **No fake implementations** for required features. No fabricated commit history/authorship.
6. **Conventional commits** (`feat:`, `fix:`, `test:`, `docs:`, `chore:`).

## Milestone ownership

### Owner - `codewithsyedabdullah` (AI + DSA + Integration)

| Milestone | Modules / responsibility |
|---|---|
| **M0** | Architecture, contracts, repo setup, roadmap, integration decisions |
| **M1** | Orchestrator skeleton, demo flow glue, state transitions integration |
| **M2 (ALL DSA)** | `algorithms/graph.py`, `bfs.py`, `dfs.py`, `priority_queue.py`, `state_machine.py`, `action_stack.py`, `astar.py` + DSA tests + docs |
| **M3 (ALL AI)** | `agent/llm_provider.py`, `agent/action_schema.py`, `agent/planner.py`, `agent/task_manager.py`, `agent/memory.py` |
| **M4-M7** | Integration across modules, final release/demo readiness |

**Acceptance:** DSA is manual + tested + used in real flow; AI outputs validated JSON actions only.

### Teammate 3 - `abdullahjamil-l` (Desktop Automation & Perception)

| Milestone | Modules / responsibility |
|---|---|
| **M1** | `perception/screen_capture.py`, `execution/mouse.py`, `execution/keyboard.py`, `execution/window_control.py`, `execution/application_launcher.py`, `execution/action_executor.py` (basic) |
| **M4** | `perception/window_detector.py`, `perception/accessibility.py`, `perception/ocr.py`, `perception/element_grounding.py` |
| **M5/M7** | Execution/perception evidence hooks, automation tests (mocked) |

**Acceptance:** real Windows actions work; UIA/OCR/grounding can locate targets; unit tests mock desktop APIs.

### Teammate 2 - `Naqiii-ii` (UI + Verification/Recovery + Storage/Tests/Docs) - NO DSA

| Milestone | Modules / responsibility |
|---|---|
| **M1** | Tkinter app shell, activity log panel, stop button wiring, config loading |
| **M5** | `verification/verifier.py`, `verification/recovery.py`, safety confirmations/limits integration |
| **M6** | `interface/dashboard.py`, `task_input.py`, `controls.py`, `screenshot_panel.py`, `status_panel.py`, `settings_panel.py`, integrated voice input/output |
| **M7** | `storage/history.py`, `storage/json_store.py`, pytest/ruff/CI, docs, installation guide |

**Acceptance:** UI is responsive and usable; verification catches failures; docs/tests/CI pass.

## File ownership map (avoid conflicts)

| Path | Primary owner |
|---|---|
| `agent/` | Owner |
| `algorithms/` | **Owner only (DSA)** |
| `perception/` | Teammate 3 |
| `execution/` | Teammate 3 |
| `interface/` | Teammate 2 |
| `verification/` | Teammate 2 |
| `storage/` | Teammate 2 |
| `tests/test_graph.py`..`test_astar.py` | Owner |
| `tests/test_execution.py` | Teammate 3 |
| `tests/` (UI/verification/integration/CI support) | Teammate 2 |
| `docs/DSA_EXPLANATION.md` | Owner |
| other docs / CI | Teammate 2 (+ Owner review) |

## Branch naming

```
feature/ai-planner
feature/windows-control
feature/screen-perception
feature/dsa-engine
feature/verification
feature/ui
feature/testing
milestone/m1-notepad-demo
```

## Credential plan (when teammates are available)

Supported credential slots (names only, for conversation context):
- `OWNER_GITHUB_TOKEN`
- `TEAMMATE_2_GITHUB_TOKEN`
- `TEAMMATE_3_GITHUB_TOKEN`

Rules (strict):
- Accept a token only when provided by the teammate in chat/secure input for an authorized GitHub operation.
- Never print, log, commit, or write the token to any file (`.env`, JSON, DB, config, git history).
- Never store tokens in Windows Credential Manager, git credential helpers, or any persistent storage.
- Keep token in memory only for the shortest necessary duration, then discard references.
- Do not configure Git credential helpers to remember tokens.
- If authentication is needed again, request the token again.
- Verify the authenticated account matches the expected GitHub username before use.
- Configure Git author name/email separately (token != commit author).
- No impersonation or unattributed commits.
- If unavailable, continue with owner account.
- If a credential is accidentally exposed, stop and notify owner; rotate/revoke per incident response (do not just hide it).

## Definition of done (for every milestone)

- Code runs (or tests pass for the module).
- No placeholder/fake required feature.
- Tests added/updated.
- Docs updated when behavior/architecture changes.
- PR reviewed and merged through GitHub workflow.
