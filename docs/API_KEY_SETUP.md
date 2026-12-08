# Adding your API key

GhostHands works **without any key** (offline skills: Notepad, web search, calculator,
screenshots, files, volume, chained commands). A key adds two things:

1. **Free-form commands** - the AI plans anything not covered by the offline skills.
2. **Accurate voice** - speech is transcribed by Whisper instead of Windows dictation.

## Easiest: inside the app
1. Run `run_ui.bat` and click **Settings / API key** (top right).
2. Pick a preset (OpenAI, Groq, Ollama) - it fills the model and URL for you.
3. Paste your key, click **Test key**, then **Save**.

The planner label on the right changes to "AI (...) + offline skills". No restart needed.

## Or edit `.env` by hand
Open `.env` (created by `setup_windows.bat`; copy `.env.example` if missing):

```env
LLM_PROVIDER=openai
LLM_API_KEY=paste-your-key-here
LLM_MODEL=gpt-4o-mini
LLM_BASE_URL=
```

`LLM_PROVIDER=openai` means "any OpenAI-compatible endpoint", not only OpenAI.

| Provider | LLM_BASE_URL | Example LLM_MODEL | Voice model |
|---|---|---|---|
| OpenAI | (leave blank) | gpt-4o-mini | whisper-1 |
| Groq | https://api.groq.com/openai/v1 | llama-3.3-70b-versatile | whisper-large-v3-turbo |
| Ollama (local, free) | http://localhost:11434/v1 | llama3.1 | (use Windows voice) |

Model names change over time - check your provider's docs. Set the voice model with
`GHOSTHANDS_STT_MODEL`. To force Windows dictation instead: `GHOSTHANDS_STT_ENGINE=windows`.

## Safety
- The key lives only in your local `.env` (git-ignored). Never commit it or paste it in chat.
- AI-generated plans are shown to you for approval before they run.
- If a key leaks, revoke it in your provider's dashboard and make a new one.

## Troubleshooting
- **HTTP 404 from the chat endpoint**: almost always a wrong *model name* for that provider
  (e.g. `gpt-4o-mini` on Groq). Pick the provider preset in Settings and press **Test key**.
- **401/403**: wrong or revoked key. **Base URL** must end in `/v1` (Groq: `/openai/v1`).
