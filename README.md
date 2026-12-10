# GhostHands

> An AI-powered desktop automation agent that understands natural-language instructions and operates a real Windows computer.

## What is GhostHands?

GhostHands is a Python-only Windows desktop-use agent. It accepts natural-language instructions and controls the actual desktop by observing the screen, planning actions, executing them, verifying results, and recovering from failures.

It is **not** a chatbot that tells you what to do - it performs the actions on your computer (with safety controls).

### Example instructions
- "Open Chrome and search for the latest AI research papers."
- "Open Notepad, write a short report, and save it."
- "Find a file on my computer and organize it into a folder."

## Core Pipeline

**Observe -> Understand -> Plan -> Execute -> Verify -> Recover**

1. **Observe** - capture screenshot, detect windows/UI elements, read text (OCR), prefer Windows accessibility (UIA).
2. **Understand** - interpret the user instruction in current screen context.
3. **Plan** - break into dependent tasks and generate validated JSON actions.
4. **Execute** - perform real Windows actions (UIA preferred, coordinates fallback).
5. **Verify** - confirm the expected result happened (never assume a click worked).
6. **Recover** - retry / re-observe / replan / ask user when something fails.

## Features / Milestones

- [x] **Milestone 0 - Research & Architecture** (docs, contracts, roadmap)
- [x] **Milestone 1 - Desktop Automation Foundation** (Notepad demo, voice input, action logging)
- [x] **Milestone 2 - DSA Engine** (manual Graph/BFS/DFS/Priority Queue/State Machine/Stack/A*)
- [x] **Milestone 3 - AI Planner** (task planning, validated JSON actions, LLM provider abstraction, memory)
- [x] **Milestone 4 - Advanced Perception** (window detection, accessibility traversal, OCR stub, element grounding)
- [x] **Milestone 5 - Verification & Recovery** (post-action checks, retry/recovery policy, safety guardrails)
- [x] **Milestone 6 - Desktop UI (Tkinter)** (dashboard, controls, logs, screenshot preview, voice controls)
- [x] **Milestone 7 - Testing, CI, Docs & Release** (pytest, ruff, GitHub Actions, docs)

## Technology

- **Python 3.11+** (Windows 10/11)
- **Tkinter** - desktop UI
- **PyAutoGUI / PyWinAuto / PyWin32** - Windows automation
- **MSS + Pillow + OpenCV** - screenshots & visual processing
- **RapidOCR (ONNX)** - OCR (lightweight, CPU-friendly; optional/stub-safe)
- **Pydantic / JSON schema validation** - safe action validation
- **Pytest + Ruff** - tests and quality
- **GitHub Actions** - CI

No arbitrary Python execution from LLM output. Every action is validated before execution.

## Installation (development)

```bash
# 1. Create/activate a virtual environment (recommended)
python -m venv .venv
.venv\Scripts\activate

# 2. Install dependencies
pip install -r requirements.txt
pip install -r requirements-dev.txt

# 3. Configure environment
copy .env.example .env
# Edit .env with your settings (never commit secrets)

# 4. Run GhostHands
python main.py
```

## Testing

```bash
python -m pytest tests/ -v
```

Lint/format:

```bash
ruff check .
ruff format .
```

## Project Structure

See `docs/ARCHITECTURE.md` for the full module map and interface contracts.

## Team

| Person | GitHub | Responsibility |
|---|---|---|
| **Owner** | `codewithsyedabdullah` | AI/LLM planner, agent orchestration, DSA engine, integration lead, releases |
| **Teammate 2** | `Naqiii-ii` | UI, verification/recovery, storage/config, testing/CI/docs support (no DSA) |
| **Teammate 3** | `abdullahjamil-l` | Desktop automation & perception (UIA/OCR/grounding/controls) |

See `docs/TEAM_WORK_ASSIGNMENT.md` and `TODO.md` for the detailed milestone assignment.

## Safety

GhostHands is designed to keep the user in control:
- Emergency stop / pause / resume
- Action timeouts and max-action limits
- Confirmation before destructive actions (delete files, send/submit/purchase)
- No arbitrary code execution from model output
- No password/API key logging

## License

Released under the MIT License (see `LICENSE`). Reference projects are credited in `docs/REFERENCES_AND_LICENSES.md`.
