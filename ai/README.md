# `ai/` — Artificial Intelligence & Agentic Reasoning

This folder contains all LLM, vision, prompt-planning, and procedural drawing logic, cleanly separated from `dsa/` (which provides the underlying data structures & algorithms).

| File | Responsibility | DSA Used |
|---|---|---|
| `providers.py` | OpenAI-compatible `base_url` normalization, presets, `/models` discovery | `dsa.LRUCache` (`O(1)` model cache) |
| `llm_client.py` | Pure-Python `/chat/completions` client with timeouts & fast-fail | — |
| `local_commands.py` | Zero-LLM instant command engine (GhostHands style) | `dsa.PrefixTrie` (`O(L)`), `dsa.RingBuffer` (`O(1)`) |
| `drawing_ai.py` | Subject-accurate Paint vector composer + `CF_DIB` clipboard paste | `dsa.cubic_bezier_points` |
| `planner.py` | System prompt, JSON plan extractor, & step validator | `dsa.TaskDAG` (`O(V + E)` topological sort) |
| `orchestrator.py` | Main agent loop routing Local -> AI -> OS/Tools | `dsa.MinPriorityQueue`, `dsa.RingBuffer` |
