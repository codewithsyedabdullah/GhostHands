# GhostHands

**100% Pure-Python Voice & Vision Desktop Automation Agent** built with a clean separation between **Data Structures & Algorithms (`dsa/`)**, **Artificial Intelligence (`ai/`)**, **OS Automation (`os_control/`)**, **Office/System Tools (`tools/`)**, and a **Desktop UI (`ui/`)**.

GhostHands sees your screen, understands what you say, and performs real desktop actions (launch apps, click, type, scroll, browse, create documents) with verification after every step.

> Fast startup, PyAV-free in-memory voice transcription, OpenAI-compatible APIs (OpenAI, OpenRouter, DeepSeek, Gemini, Anthropic, Vercel, Ollama, LM Studio, or any custom Base URL), and 97 automated unit tests.

## Key Features

- **PyAV-Free Voice Control:** `ai/voice.py` decodes WAV bytes directly in memory into normalized 1D `float32` NumPy arrays passed straight to cached `faster-whisper` (`WhisperModel.transcribe`), eliminating `open() got an unexpected keyword argument 'metadata_errors'`.
- **8-Tier Silent Windows Launcher (`os_control/launcher.py`):** Zero raw PowerShell `Start-Process` error dumps and zero black console flashes (`CREATE_NO_WINDOW`). Checks direct paths, 60+ `KNOWN_APPS`, Levenshtein fuzzy match, Windows Registry `App Paths`, cached Start Menu `.lnk`/`.url` (`LRUCache`), UWP `shell:AppsFolder`, `shutil.which`, and smart web fallbacks.
- **Fast-Tech Modules:** SSE token streaming (`ai/chat_stream.py`), Devanagari/Roman-Urdu command normalization (`ai/hinglish.py`), sub-millisecond OCR label matching (`ai/pointing_fast.py`), and open-window tab deduplication (`os_control/desktop_state.py`).
- **Safety and Reliability:** `SafetyGate` confirmations for destructive actions, `KillSwitch` (`Esc` twice), Private App capture mode, per-app notes, multi-step command routing (never hijacks "open X and Y" into `open_app`), and concise one-line error messages.
- **Real Gemini Live Pipeline:** `ai/gemini_live.py` and `ai/duplex.py` provide real-time voice/vision sessions with tool dispatching, resumption, and live recovery.

## Reliability Layer

Every click, scroll, keypress, window focus, and app launch is **performed, then checked against the real screen**. The result handed back to the model is the truth (`ok`, `verified`, `message`), not "the function didn't crash".

- **Scroll** (`os_control/actions.py::verified_scroll`): finds the real target window (never GhostHands' own orb/bar), puts the cursor over the content, sends the wheel, then compares before/after frames for a clean vertical shift and its direction. If the wheel is ignored it focuses the window and falls back to PageUp/PageDown. If nothing moved it reports "NOTHING moved".
- **Click** (`verified_click`): snaps to the labelled UI Automation control (or the centre of the button under the point), catches "aimed at A, hit B" misclicks, and reports the element actually under the cursor plus whether the screen reacted.
- **Open app** (`os_control/app_resolver.py`, `verified_open_app`): exact name match first, a lone short word never matches a bigger product, fuzzy only for 1-2 typos, ambiguity is reported, portable installs and PATH CLIs are discovered, and after launch it waits for a window of that app.
- **Type / press / focus:** refuses to type into GhostHands itself, then verifies the screen reacted or the window is truly in front.
- **`observe` tool:** ground-truth snapshot (front window, open windows, clickable controls with 0..1000 coords, cursor) plus a fresh frame.
- **Gemini Live prompt and tools:** truth rules (only claim success when `verified=true`), honest about whether screenshots are on, and repeated scrolls/clicks are not silently swallowed as duplicates.

## Folder Structure

```text
GhostHands/
├── dsa/                       # Pure Data Structures & Algorithms (zero AI/UI deps)
│   ├── linked_list.py         # DoublyLinkedList
│   ├── stack.py               # Stack (LIFO) for DFS & undo/history
│   ├── queue.py               # Queue (FIFO) for BFS & task buffering
│   ├── priority_queue.py      # Binary Min-Heap MinPriorityQueue
│   ├── trie.py                # PrefixTrie for instant command lookup
│   ├── lru_cache.py           # Doubly-Linked List + HashMap LRUCache
│   ├── ring_buffer.py         # Circular RingBuffer for rolling context
│   ├── graph.py               # TaskDAG topological sort & Cubic Bezier
│   ├── levenshtein.py         # DP edit distance for fuzzy matching
│   ├── bezier_path.py         # Minimum-jerk human-like pointer trajectories
│   ├── bounding_box.py        # Rect & screen bounds geometry
│   └── frame_dedup.py         # dHash + Hamming frame deduplication
├── ai/                        # AI, LLM, Vision, Voice & Search
│   ├── orchestrator.py        # Observe -> Think -> SafetyGate -> Execute -> Verify
│   ├── planner.py             # Tolerant JSON plan parser + TaskDAG ordering
│   ├── gemini_live.py         # Real-time Gemini Live voice/vision pipeline
│   ├── duplex.py              # Thread-safe EventBus & DuplexStatus
│   ├── local_commands.py      # Zero-LLM Trie + RingBuffer command router
│   ├── safety_gate.py         # Confirm/deny policy & secret redaction
│   ├── llm_client.py          # OpenAI-compatible + Ollama native client
│   ├── providers.py           # Base URL normalization, presets & /models discovery
│   ├── voice.py               # Continuous VAD + PyAV-free float32 transcription
│   ├── search.py              # BFS, DFS & A* using dsa/ Queue, Stack & Heap
│   ├── neural_net.py          # IntentMLP classifier
│   ├── grounding.py           # Deixis & UI element coordinate grounding
│   ├── pointing_fast.py       # Fast unambiguous OCR label matcher
│   ├── hinglish.py            # Devanagari/Roman-Urdu normalizer
│   ├── chat_stream.py         # SSE token streaming client
│   ├── drawing_ai.py          # Dynamic vector Paint composer
│   └── app_notes.py           # Per-app automation hints
├── base/                      # Core support: activity, costs, providers, live recovery, MCP
├── os_control/                # OS & Browser Automation
│   ├── launcher.py            # 8-tier silent app/folder/UWP/web launcher
│   ├── actions.py             # Verified click/scroll/type/press actions
│   ├── app_resolver.py        # Exact & fuzzy app resolution
│   ├── verify.py              # Post-action screen verification
│   ├── input_controller.py    # DPI-aware mouse/keyboard/overlays & KillSwitch
│   ├── screen_capture.py      # Screen capture, UIA inspector & pixel diff
│   ├── window_manager.py      # Foreground window info & focus
│   ├── desktop_state.py       # Open-window snapshot & tab dedup
│   └── browser.py             # Validated browser navigation
├── tools/                     # Office, Filesystem, System & Media utilities
├── ui/                        # 100% Pure-Python PySide6 UI
│   ├── ghosthands_bar_ui.py   # Always-on floating command bar & compact orb (one window/session)
│   ├── ghosthands_palette.py  # Obsidian glass dark/light palette tokens
│   └── cursor_overlay.py      # Click-through on-screen guidance overlays
├── tests/                     # 97 automated unit & regression tests
├── assets/                    # logo.ico, logo.png, logo_256.png
├── run_ghosthands.bat         # One-click Windows launcher
├── requirements.txt
└── main.py
```

## Quick Start (Windows)

```powershell
# Double-click run_ghosthands.bat, OR run manually:
pip install -r requirements.txt
python main.py --doctor   # Verify mic, screen capture, UIA and model catalog
python main.py            # Launch the GhostHands UI
```

### CLI and Diagnostics

```powershell
python main.py --cli "open notepad"
python main.py --cli "open youtube and search python"
python main.py --models   # List models from your active Base URL / API key
python main.py --bench    # Benchmark screen capture latency
python main.py --mcp      # Run the local stdio JSON-RPC MCP server
python main.py --orb      # Launch in compact orb mode
python -m pytest tests/ -q
```

## Verification

Verified on Python 3.11 / Windows:

```powershell
python -m ruff check .      # All checks passed
python -m pytest tests/ -q  # 97 passed
python -m unittest discover -s tests -q  # Ran 97 tests - OK
```

Only GhostHands naming is used throughout the codebase, documentation, tests, filenames, and UI strings.

No secrets are committed. API keys go only in your local `.env` (gitignored).
