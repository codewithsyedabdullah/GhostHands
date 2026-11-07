"""AI, LLM, Vision, Voice, Search, Neural Net, and GhostHands Fast-Tech package."""

from ai.chat_stream import IncompleteStreamError, iter_sse_events, stream_chat_completion
from ai.drawing_ai import draw_in_paint, render_primitives
from ai.gemini_live import GeminiLiveSession
from ai.hinglish import normalize_hinglish_command, romanize_hinglish
from ai.llm_client import LLMClient, LLMError
from ai.local_commands import LocalCommands
from ai.neural_net import IntentMLP
from ai.orchestrator import AgentOrchestrator
from ai.planner import build_messages, normalize_step, parse_and_order_plan
from ai.pointing_fast import match_label_coords
from ai.providers import PROVIDER_PRESETS, fetch_models, normalize_base_url
from ai.search import UITreeNode, astar_plan, bfs_find_ui, dfs_find_ui
from ai.voice import VoiceRecorder, check_microphone, transcribe_wav

__all__ = [
    "AgentOrchestrator",
    "GeminiLiveSession",
    "IncompleteStreamError",
    "IntentMLP",
    "LLMClient",
    "LLMError",
    "LocalCommands",
    "PROVIDER_PRESETS",
    "UITreeNode",
    "VoiceRecorder",
    "astar_plan",
    "bfs_find_ui",
    "build_messages",
    "check_microphone",
    "dfs_find_ui",
    "draw_in_paint",
    "fetch_models",
    "iter_sse_events",
    "match_label_coords",
    "normalize_base_url",
    "normalize_hinglish_command",
    "normalize_step",
    "parse_and_order_plan",
    "render_primitives",
    "romanize_hinglish",
    "stream_chat_completion",
    "transcribe_wav",
]
