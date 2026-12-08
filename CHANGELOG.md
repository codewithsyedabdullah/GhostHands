# Changelog - GhostHands

## [Unreleased]

### v0.3
- Modern chat-style UI (customtkinter): rounded cards, message bubbles, live plan card with step icons, sidebar quick actions + history, status pill, screenshot bubbles; classic UI kept as automatic fallback
- Voice commands now ignore filler ("Hello, can you please ...") and "open chrome and search X" launches Chrome with the search URL
- Groq/other hosts: wrong default model (gpt-4o-mini) is auto-corrected; HTTP errors now show the provider's real message; "Test key" also checks the model name

### Added (v0.2)
- Offline skills engine: web search, YouTube, websites, calculator, screenshots, create file, volume, show desktop, scroll, key presses, time/date, and chained commands - no API key needed
- Accurate voice: microphone auto start/stop + Whisper transcription (OpenAI-compatible), improved Windows dictation fallback, transcript cleanup
- Rebuilt UI: example chips, plan table with live step status and progress bar, command history, plan-approval dialog, Settings dialog (API key presets, Test key, saves to .env)
- New actions `open_url` and `write_file`; app allow-list for `launch_app`; `repeat` for hotkeys
- `docs/API_KEY_SETUP.md`

### Fixed
- UI crashed on launch: Tk widget constructors rejected tuple padding (`pady=(0, 18)`); moved to `pack()` (regression test added)
- Notepad demo never saved the file (it stopped at the Save dialog) and "verified" nothing; it now types the path, confirms, and verifies the file on disk
- Typed text from the UI/CLI was ignored (always "Hello from GhostHands"); quoted text in the instruction is now used
- Retry logic never retried (task was reset to pending, then immediately marked failed); failed steps now retry per `max_retries`, then abort
- Verification step never ran (invalid FSM transition); state machine flow is now PLANNING -> OBSERVING -> EXECUTING -> VERIFYING -> COMPLETED/FAILED
- Pause did nothing between steps; it is now a reliable flag checked before every step
- Cleanup sent Alt+F4 / Alt+N blindly (could close or type into the wrong window); now only closes the saved demo window if it can be focused
- `speak()` could crash a thread when PowerShell is missing; voice is now best-effort
- Orchestrator could not be reused for a second run; per-run state is now reset
- `read_text` action could read any file; it is now restricted to `GHOSTHANDS_ALLOWED_DIRECTORIES`
- OpenAI provider needed an `openai` package that was not in requirements; it now uses `requests`
- Heavy unused dependencies (opencv, rapidocr) moved to `requirements-optional.txt`
- UTF-8 BOMs removed from source files

### Added
- `python main.py --run "<instruction>"` (LLM or offline planning, plan shown for approval)
- Real OCR via RapidOCR when installed (graceful empty result otherwise)
- Windows helper scripts: `setup_windows.bat`, `run_ui.bat`, `run_demo.bat`, `run_tests.bat`
- 27 new tests (planner, orchestrator flow, retries, LLM provider, recovery, safety)

### Added
- Initial project scaffold: architecture, docs, team work assignment, CI workflow
- Tkinter desktop UI with dark theme, command center, activity log, system status, safety panel
- Integrated voice input/output using free Windows built-in SAPI (speech recognition + TTS)
- Action schema validation (Pydantic) - all LLM-produced actions validated before execution
- Windows execution primitives: application launcher, mouse, keyboard, window control
- Screen capture via MSS
- Action history storage (JSON save/load)
- File verification helpers (exists / contains expected text)
- Phase 1 Notepad demo orchestrator: launch Notepad -> type -> save -> verify file content -> close
- Intent router for voice/text commands (Phase 1 supported flow)
- Unit tests: action schema, executor, history, verifier, orchestrator, intent router (11 tests)
- GitHub Actions CI (tests + ruff on push/PR)
- `.gitignore`, `.env.example`, LICENSE (MIT), README, CONTRIBUTING, TODO, ARCHITECTURE, DSA_EXPLANATION, INSTALLATION, REFERENCES_AND_LICENSES, TEAM_WORK_ASSIGNMENT

### Security
- No GitHub tokens persisted in files, `.env`, git config, credential helpers, or Windows Credential Manager
- `.env` is gitignored; only `.env.example` is committed
- No arbitrary code execution from model output
- Secrets never logged

### Team assignment (locked)
- Owner (`codewithsyedabdullah`): AI/LLM planner, DSA engine (all), orchestration, integration, releases
- Teammate 2 (`Naqiii-ii`): UI + Verification/Recovery + Storage/Config + Testing/CI/Docs support (no DSA)
- Teammate 3 (`abdullahjamil-l`): Desktop Automation & Perception (UIA/OCR/grounding/controls)

## [0.1.0] - 2026-12-23

### Added
- Phase 1 milestone complete: working Notepad demo on Windows
- Voice command auto-execution (speak -> text -> run)
- Pause/Resume/Stop controls in GUI
- Action history displayed in activity log
