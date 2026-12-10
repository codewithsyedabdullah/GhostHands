# Changelog - GhostHands

## [Unreleased]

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
