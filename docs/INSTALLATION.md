# Installation (Windows 10/11)

## Prerequisites
- Windows 10/11
- Python 3.11.x
- Git
- (Optional) Microphone + audio drivers for voice input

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

## Voice input (optional)

Voice is optional and disabled by default. Planned approach:
- Use Windows speech recognition / SpeechRecognition backend for speech-to-text.
- Push-to-talk button in UI sends recognized text into the same validated planning pipeline.

If you enable voice, install optional audio packages (see comments in `requirements.txt`) and set:
```env
GHOSTHANDS_VOICE_ENABLED=true
```

## Troubleshooting
- If PyAutoGUI fails on multi-monitor/DPI setups, run with consistent scaling and prefer UIA actions.
- If OCR is slow, use smaller capture regions.
- If permissions block UI automation, run terminal as normal user (not elevated mismatch with target app).
