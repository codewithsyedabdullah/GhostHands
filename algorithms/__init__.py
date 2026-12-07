"""GhostHands manually-implemented Data Structures & Algorithms.

All structures are implemented from scratch (no stdlib graph/heap libraries)
and are used in real agent flow:

- graph          -> task dependencies + topological execution order
- bfs            -> bounded UI element search by level
- dfs            -> UI hierarchy traversal
- priority_queue -> prioritize ready actions/tasks
- state_machine  -> enforce agent lifecycle transitions
- action_stack   -> action history / recovery undo path
- astar          -> bounded navigation candidate ranking
"""

from .action_stack import ActionRecord, ActionStack, Stack, action_stack
from .astar import astar, manhattan
from .bfs import bfs
from .dfs import dfs
from .graph import Graph
from .priority_queue import PriorityQueue
from .state_machine import AGENT_STATES, AGENT_TRANSITIONS, StateMachine, build_agent_fsm

__all__ = [
    "Graph",
    "bfs",
    "dfs",
    "PriorityQueue",
    "StateMachine",
    "build_agent_fsm",
    "AGENT_STATES",
    "AGENT_TRANSITIONS",
    "Stack",
    "ActionRecord",
    "ActionStack",
    "action_stack",
    "astar",
    "manhattan",
]
