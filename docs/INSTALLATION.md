# Installation (Windows 10/11)

## Prerequisites
- Windows 10/11
- Python 3.11.x
- Git
- Microphone + audio drivers for voice input/output (Windows built-in SAPI)

## Setup

```powershell
# clone
git clone https://github.com/codewithsyedabdullah/GhostHands.git
cd GhostHands

# virtual environment
python -m venv .venv
.venv\Scripts\activate

# install deps (requirements-dev.txt already includes requirements.txt)
pip install -r requirements-dev.txt

# config
copy .env.example .env
```

Edit `.env` locally. Never commit real API keys or tokens.

## Run

```powershell
python main.py                  # desktop UI
python main.py --demo-notepad   # Notepad demo, terminal only
```

Shortcut: `setup_windows.bat` once, then `run_ui.bat`.

## Test

```powershell
python -m pytest tests/ -v
ruff check .
```

## Voice input/output (built-in, free)

Voice is integrated by default using Windows built-in speech APIs (free, local).
- Speech-to-text uses Windows `System.Speech.Recognition`.
- Text-to-speech uses Windows `System.Speech.Synthesis`.

Voice settings in `.env`:
```env
GHOSTHANDS_VOICE_ENABLED=true
GHOSTHANDS_VOICE_SPEAK_RESPONSES=true
```

## Troubleshooting
- Do not touch the mouse/keyboard during a run. To abort, move the mouse into a screen corner.
- Windows 11 Notepad restores old tabs; GhostHands opens a fresh tab (Ctrl+N) so nothing existing is overwritten.
- If the Save dialog is slow on your PC, increase the `wait` seconds in `build_notepad_plan` (`agent/planner.py`).
- If PyAutoGUI fails on multi-monitor/DPI setups, run with consistent scaling and prefer UIA actions.
- If OCR is slow, use smaller capture regions.
- If permissions block UI automation, run terminal as normal user (not elevated mismatch with target app).
