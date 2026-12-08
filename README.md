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

**Observe → Understand → Plan → Execute → Verify → Recover**

1. **Observe** - capture screenshot, detect windows/UI elements, read text (OCR), prefer Windows accessibility (UIA).
2. **Understand** - interpret the user instruction in current screen context.
3. **Plan** - break into dependent tasks and generate validated JSON actions.
4. **Execute** - perform real Windows actions (UIA preferred, coordinates fallback).
5. **Verify** - confirm the expected result happened (never assume a click worked).
6. **Recover** - retry / re-observe / replan / ask user when something fails.

## Features (planned / in progress)

- [x] Project architecture & team work assignment (Phase 0)
- [x] Phase 1 demo: open Notepad, type text, save file, verify content, show action history
- [ ] Manual DSA engine (Graph, BFS, DFS, Priority Queue/Heap, FSM, Stack, A*) used in real agent flow
- [ ] AI planner (LLM provider abstraction, structured JSON actions, validated execution)
- [ ] Accessibility + OCR + visual grounding
- [ ] Verification & recovery
- [ ] Tkinter desktop dashboard (preview, logs, controls, settings)
- [x] Voice input/output (free Windows speech recognition + TTS)
- [x] Safety controls: pause/resume/stop, confirmations, limits, no arbitrary code execution

## Technology

- **Python 3.11+** (Windows 10/11)
- **Tkinter** - desktop UI
- **PyAutoGUI / PyWinAuto / PyWin32** - Windows automation
- **MSS + Pillow + OpenCV** - screenshots & visual processing
- **RapidOCR (ONNX)** - OCR (lightweight, CPU-friendly)
- **Pydantic / JSON schema validation** - safe action validation
- **Pytest + Ruff** - tests and quality
- **GitHub Actions** - CI

No arbitrary Python execution from LLM output. Every action is validated before execution.

## Quick start (Windows 10/11, Python 3.11+)

Double-click, in this order:

1. `setup_windows.bat` - creates `.venv`, installs dependencies, creates `.env`
2. `run_ui.bat` - opens the GhostHands desktop app (click **Run Demo**)

Or from a terminal:

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements-dev.txt
copy .env.example .env

python main.py                  # desktop UI
python main.py --demo-notepad   # Notepad demo from the terminal
python main.py --demo-notepad --text "My own text"
python main.py --run "Open Notepad and write 'hi'"   # plan + approve + run
```

### What you can say (no API key needed)

- `Open Notepad and write 'Hello team'` (saved + verified on disk)
- `Search Google for best laptops` / `search for cats on YouTube` / `open github.com`
- `Calculate 125 * 8` / `what is twelve times seven`
- `Take a screenshot` / `volume up` / `show desktop` / `what time is it`
- `Create a file named todo with text buy milk`
- Chains: `Open Calculator and then take a screenshot`

Add an API key (see `docs/API_KEY_SETUP.md`) for free-form commands and Whisper voice.

**While a run is active, do not touch the mouse or keyboard** - GhostHands is
driving them. Emergency stop: slam the mouse into any screen corner (PyAutoGUI
fail-safe), or press **Stop** in the UI.

The default planner is offline (`LLM_PROVIDER=mock`). To let an LLM plan
arbitrary tasks, set `LLM_PROVIDER=openai` and `LLM_API_KEY` in `.env`
(`LLM_BASE_URL` points to any OpenAI-compatible server, e.g. a local Ollama).
Every LLM plan is schema-validated and shown for approval before it runs.

Optional OCR: `pip install -r requirements-optional.txt`.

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
