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

# install deps
pip install -r requirements.txt
pip install -r requirements-dev.txt

# config
copy .env.example .env
```

Edit `.env` locally. Never commit real API keys or tokens.

## Run

```powershell
python main.py
```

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
- If PyAutoGUI fails on multi-monitor/DPI setups, run with consistent scaling and prefer UIA actions.
- If OCR is slow, use smaller capture regions.
- If permissions block UI automation, run terminal as normal user (not elevated mismatch with target app).
