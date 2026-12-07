# DSA Explanation (GhostHands)

This document explains the **manually implemented** Data Structures & Algorithms used by GhostHands.
Each algorithm will include: purpose, where used, complexity, and tests.

> Status: COMPLETE — all 7 algorithms implemented from scratch and integrated into real agent flow.

## 1. Graph (Adjacency List) - `algorithms/graph.py`
- **Purpose:** model task dependencies (task B depends on task A).
- **Used in:** `agent/task_manager.py` to compute valid execution order.
- **Operations:** add/remove vertex, add/remove edge, neighbors, cycle detection, topological sort.
- **Complexity:** add vertex/edge O(1) amortized; remove edge O(k) (neighbors); cycle detection/toposort O(V+E). Space O(V+E).

## 2. BFS - `algorithms/bfs.py`
- **Purpose:** bounded breadth-first exploration.
- **Used in:** `perception/element_grounding.py` to find nearest matching UI element by depth/level.
- **Complexity:** O(V+E) time, O(V) space.

## 3. DFS - `algorithms/dfs.py`
- **Purpose:** depth-first traversal of hierarchical structures.
- **Used in:** `perception/accessibility.py` to walk UI/control trees and collect connected elements.
- **Complexity:** O(V+E) time, O(V) space (stack/recursion depth).

## 4. Priority Queue (Binary Heap) - `algorithms/priority_queue.py`
- **Purpose:** pick highest-priority ready action/task.
- **Used in:** orchestrator/task manager (urgency, dependency readiness, retry penalty, cost).
- **Complexity:** push/pop O(log n), peek O(1), build/space O(n).

## 5. State Machine - `algorithms/state_machine.py`
- **Purpose:** enforce legal agent lifecycle transitions.
- **States:** `IDLE, PLANNING, OBSERVING, EXECUTING, VERIFYING, RECOVERING, PAUSED, COMPLETED, FAILED, STOPPED`.
- **Used in:** `agent/orchestrator.py` to prevent invalid flow.
- **Complexity:** transition/check O(1) time, O(S + T) space.

## 6. Stack - `algorithms/action_stack.py`
- **Purpose:** LIFO action history for recovery/undo-where-safe.
- **Used in:** verification/recovery and history tracking.
- **Complexity:** push/pop/peek O(1), space O(n).

## 7. A* Search - `algorithms/astar.py`
- **Purpose:** bounded least-cost path/search in a defined UI/grid graph.
- **Used in:** element grounding/navigation candidate selection (bounded space only).
- **Heuristic:** Manhattan/Euclidean distance to target (admissible for grid moves used).
- **Note:** Not claimed as globally optimal for arbitrary desktop interfaces.
- **Complexity:** depends on heuristic; worst-case exponential in bad cases, typical much less. Space O(V) for open/closed sets.

## Test mapping
- `tests/test_graph.py`
- `tests/test_bfs.py`
- `tests/test_dfs.py`
- `tests/test_priority_queue.py`
- `tests/test_state_machine.py`
- `tests/test_action_stack.py`
- `tests/test_astar.py`
- `tests/test_planner.py` (Graph + Priority Queue + State Machine integration)
- `tests/test_element_grounding.py` (BFS + A* integration)
- `tests/test_accessibility.py` (DFS integration)

## Integration map
| Algorithm | Module | Real use in GhostHands |
|-----------|--------|------------------------|
| Graph | `agent/task_manager.py`, `agent/planner.py` | Task dependencies + topological execution order |
| BFS | `perception/element_grounding.py` | Nearest matching UI element by level |
| DFS | `perception/accessibility.py` | UI/control tree traversal |
| Priority Queue | `agent/task_manager.py`, `agent/planner.py` | Ready-task prioritization |
| State Machine | `agent/orchestrator.py`, `agent/planner.py` | Agent lifecycle transitions |
| Action Stack | `agent/orchestrator.py`, `verification/recovery.py` | Action history / recovery undo |
| A* | `perception/element_grounding.py` | Bounded least-cost navigation ranking |
