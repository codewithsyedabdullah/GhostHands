# GhostHands Architecture (Phase 0)

## Goal
A Python-only Windows 10/11 desktop agent that turns natural language into **safe, verified, real desktop actions**.

## Core loop

**Observe → Understand → Plan → Execute → Verify → Recover**

```mermaid
flowchart TD
    U[User / Tkinter UI] --> O[Orchestrator FSM]
    O --> P[Perception: screenshot + UIA + OCR]
    P --> PL[Planner: NL -> tasks -> JSON actions]
    PL --> V1[Validate schema/safety]
    V1 --> E[Executor: mouse/keyboard/window/app]
    E --> VE[Verifier: postconditions]
    VE -->|pass| O
    VE -->|fail| R[Recovery: retry/reobserve/replan/ask]
    R --> O
```

## Module boundaries

- `interface/` - Tkinter UI only (no direct OS automation logic). Sends commands, renders events.
- `agent/` - orchestration, planning, task management, memory, action schema, LLM provider abstraction.
- `perception/` - screenshots, window detection, UIA tree, OCR, element grounding.
- `execution/` - real desktop control primitives and action dispatcher (allowlisted).
- `verification/` - postcondition checks and recovery decisions.
- `algorithms/` - **manual DSA** used by agent (graph, BFS, DFS, heap PQ, FSM, stack, A*).
- `storage/` - history and JSON persistence.

## Contracts (interfaces)

### Observation
Produced by perception:
- `timestamp`
- `active_window` (title/process/bbox)
- `windows[]`
- `screenshot` (path or bytes)
- `uia_elements[]` (name/type/bbox/state)
- `ocr_text[]` (text/bbox/confidence)

### Action (JSON, validated)
Produced by planner, consumed by executor:
- `id`: string
- `type`: `launch_app|focus_window|click|type_text|hotkey|scroll|wait|capture|read_text`
- `target`: UIA selector / text match / coords fallback / window
- `params`: action-specific args
- `preconditions` / `postconditions`
- `risk_level`: `low|medium|high`
- `requires_confirmation`: bool
- `timeout_s`, `max_retries`

### ActionResult / VerificationResult
- `status`: `success|failed|skipped`
- `message`
- `evidence` (screenshot/path/text/ui state)
- `verified`: bool + reason

## Safety model
- Allowlisted action types only.
- Schema validation before execution.
- No `eval`/`exec` of model output.
- Confirm before destructive/critical actions (delete/send/submit/purchase).
- Max actions + per-action timeout + emergency stop/pause/resume.
- Secrets never logged.

## Threading model
- Tkinter main thread: UI rendering/events.
- Worker thread: orchestrator loop.
- Thread-safe queue for UI updates (logs, screenshots, state, progress).

## DSA usage (real)
- Graph: task dependencies + topological execution order.
- BFS: bounded UI element/tree search by proximity/level.
- DFS: UI hierarchy traversal/export.
- Priority Queue (binary heap): prioritize ready actions/tasks.
- FSM: enforce agent states/transitions.
- Stack: action history / recovery undo path.
- A*: bounded path/navigation search with heuristic.

## Voice (integrated)
Voice is integrated as an interface-layer feature:
- Push-to-talk button in Tkinter.
- Speech-to-text engine (Windows SAPI / SpeechRecognition backend) converts audio -> text.
- The resulting text goes through the same planner/validation pipeline (no special privileges).
- Voice is enabled by default (free Windows SAPI). Text input also remains available.
