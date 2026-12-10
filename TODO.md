# GhostHands - Development Roadmap

Nobody pushes to `main` directly - work on a `feature/<name>` or `milestone/<name>` branch
and open a PR into `develop` (stable releases merge `develop` -> `main`).

## MILESTONE 0 - Research & Architecture  ✅ COMPLETE (Phase 0)
- [x] Inspect reference repositories (UFO, Agent S, WindowsAgent, PyAutoGUI, PyWinAuto)
- [x] Compare architectures and capture design takeaways
- [x] Define module interfaces and action schema contract
- [x] Define DSA integration plan (real usage, not demos)
- [x] Define 3-person work split (Owner = AI + DSA + integration; T2/T3 split rest; T2 no DSA)
- [x] Create project scaffold, docs, TODO, team assignment, CI skeleton
- [x] Prepare GitHub setup plan (owner account now; teammate tokens later)

## MILESTONE 1 - Desktop Automation Foundation (First Working Demo)  ⬜ IN PROGRESS
**Goal:** prove GhostHands can genuinely control Windows.

- [ ] `perception/screen_capture.py` - MSS screenshot capture
- [ ] `execution/mouse.py` - mouse move/click/scroll (PyAutoGUI wrapper)
- [ ] `execution/keyboard.py` - type text / hotkeys
- [ ] `execution/window_control.py` - focus/find windows
- [ ] `execution/application_launcher.py` - launch Notepad/apps
- [ ] `execution/action_executor.py` - validate + dispatch actions
- [ ] `verification/verifier.py` - basic post-action checks (file exists/content)
- [ ] `agent/orchestrator.py` - minimal Observe/Execute/Verify loop
- [ ] `interface/app.py` + basic dashboard/logs/stop button
- [ ] **Demo:** open Notepad -> type `Hello from GhostHands` -> save to test folder -> verify file exists + content -> show action history -> allow stop
- [ ] Unit tests for action schema/validation and executor logic (mocked desktop)

**Acceptance:** demo runs on Windows 10/11, creates/verifies file, shows history, can be stopped.

## MILESTONE 2 - DSA Engine (Owner)  ⬜ NOT STARTED
- [ ] `algorithms/graph.py` - adjacency list graph (add/remove vertex/edge, cycle detection, topo sort)
- [ ] `algorithms/bfs.py` - bounded BFS for UI/navigation exploration
- [ ] `algorithms/dfs.py` - DFS for UI hierarchy traversal
- [ ] `algorithms/priority_queue.py` - binary-heap priority queue
- [ ] `algorithms/state_machine.py` - FSM with enforced transitions
- [ ] `algorithms/action_stack.py` - action history / recovery stack
- [ ] `algorithms/astar.py` - A* for bounded navigation
- [ ] Integrate DSA into real agent flow (task manager/orchestrator/grounding/recovery)
- [ ] Pytest unit tests for every DSA module
- [ ] `docs/DSA_EXPLANATION.md` with purpose, real usage, complexity

**Acceptance:** all DSA tests pass; each algorithm is used by GhostHands (not demo-only).

## MILESTONE 3 - AI Planner (Owner)  ⬜ NOT STARTED
- [ ] `agent/llm_provider.py` - provider abstraction (API now, local-model ready)
- [ ] `agent/action_schema.py` - structured JSON action schema + validation
- [ ] `agent/planner.py` - NL instruction -> task decomposition -> JSON plan
- [ ] `agent/task_manager.py` - graph-backed dependencies + ready queue
- [ ] `agent/memory.py` - short-term run context
- [ ] Replanning on failure / ambiguous instruction clarification
- [ ] Safety: no arbitrary code execution from model output

**Acceptance:** natural-language command produces validated JSON plan and executes safely.

## MILESTONE 4 - Advanced Perception  ⬜ NOT STARTED
- [ ] `perception/window_detector.py` - active/top windows
- [ ] `perception/accessibility.py` - UIA tree/elements (PyWinAuto)
- [ ] `perception/ocr.py` - RapidOCR text extraction
- [ ] `perception/element_grounding.py` - fuse UIA/OCR/vision for target selection
- [ ] Use BFS/DFS/A* where appropriate for bounded element search

**Acceptance:** agent can locate UI targets using accessibility/OCR/visual fallback.

## MILESTONE 5 - Verification & Recovery  ⬜ NOT STARTED
- [ ] `verification/verifier.py` - postcondition checks (UI/text/file/state)
- [ ] `verification/recovery.py` - retry / re-observe / replan / ask user
- [ ] Action history stack integration for recovery/undo-where-safe
- [ ] Safety confirmations for destructive/critical actions

**Acceptance:** failed actions are detected and handled safely; no blind success assumptions.

## MILESTONE 6 - Desktop UI (Tkinter)  ⬜ NOT STARTED
- [ ] Dashboard layout (branding, status, progress)
- [ ] Task input + run/pause/resume/stop controls
- [ ] Live screenshot preview
- [ ] Action history / logs / errors
- [ ] Settings (provider/model/config)
- [x] Voice input/output button (free Windows speech recognition + TTS)
- [ ] Responsive UI (worker thread; no freezing)

**Acceptance:** user can run/monitor/stop tasks from GUI.

## MILESTONE 7 - Testing, CI, Docs & Release  ⬜ NOT STARTED
- [ ] Unit tests (DSA, schema, planner logic, verifier, storage)
- [ ] Integration tests (mocked desktop; Windows smoke test script)
- [ ] Ruff lint/format clean
- [ ] GitHub Actions workflow passing
- [ ] Docs: ARCHITECTURE, DSA_EXPLANATION, INSTALLATION, CONTRIBUTING, REFERENCES
- [ ] Demo script/video instructions
- [ ] Final release tag

**Acceptance:** tests pass, docs complete, demo reproducible.

---

## Progress summary

| Milestone | Status | Owner | Notes |
|---|---|---|---|
| M0 - Research & Architecture | ✅ COMPLETE | Owner | Phase 0 plan + scaffold |
| M1 - Desktop Automation Foundation | 🟡 IN PROGRESS | Owner + T2 + T3 | First Notepad demo |
| M2 - DSA Engine | ⬜ NOT STARTED | **Owner** | Manual DSA + tests |
| M3 - AI Planner | ⬜ NOT STARTED | **Owner** | LLM + JSON actions |
| M4 - Advanced Perception | ⬜ NOT STARTED | T3 (+Owner integration) | UIA/OCR/grounding |
| M5 - Verification & Recovery | ⬜ NOT STARTED | T2 (+Owner integration) | Verify/recover/safety |
| M6 - Desktop UI | ⬜ NOT STARTED | T2 | Tkinter dashboard + voice option |
| M7 - Testing/CI/Docs/Release | ⬜ NOT STARTED | T2 + Owner | Quality + release |

## Team split (3 people)

| Person | GitHub | Owns |
|---|---|---|
| **Owner** | `codewithsyedabdullah` | **AI/LLM, DSA (all), orchestration, integration, releases** (+ owner-assigned tasks) |
| **Teammate 2** | `Naqiii-ii` | UI, verification/recovery, storage/config, tests/CI/docs support (**no DSA**) |
| **Teammate 3** | `abdullahjamil-l` | Windows automation & perception (capture, controls, UIA, OCR, grounding, executor primitives) |

## Commit convention

```
feat:  <new feature>
fix:   <bug fix>
test:  <added or updated tests>
docs:  <documentation change>
chore: <maintenance>
refactor: <internal restructure>
```

Every commit must represent genuine progress. No backdating, no fabricated authorship, no empty commits.
