# `dsa/` — Pure Data Structures & Algorithms

All files in this folder are **100% pure Python** with **zero AI, LLM, or UI dependencies**, making them easy to inspect, unit-test, and explain for a DSA + AI project.

| File | Data Structure / Algorithm | Time Complexity | Space Complexity | Where Used |
|---|---|---|---|---|
| `trie.py` | **Prefix Trie** | `O(L)` insert/search | `O(N * L)` | `ai/local_commands.py` instant command & app lookup |
| `lru_cache.py` | **Doubly-Linked List + HashMap LRU Cache** | `O(1)` get/put | `O(C)` | Caching fetched `/models` lists & screen observations |
| `priority_queue.py` | **Binary Min-Heap Priority Queue** | `O(log N)` push/pop | `O(N)` | `ai/orchestrator.py` step scheduling & retry priority |
| `ring_buffer.py` | **Circular Ring Buffer** | `O(1)` append/evict | `O(C)` | Bounded conversation history & 15s scroll memory |
| `graph.py` | **DAG Topological Sort (Kahn's BFS) + Cubic Bezier** | `O(V + E)` | `O(V + E)` | Multi-step plan validation & smooth cursor/Paint curves |
| `levenshtein.py` | **DP Levenshtein Edit Distance** | `O(M * N)` | `O(min(M, N))` | Fuzzy matching app names and UI control labels |
