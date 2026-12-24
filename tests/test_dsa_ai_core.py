"""Unit tests for integrated core DSA, AI (Search + MLP), and PyAV-free voice transcription."""

from __future__ import annotations

import math
import struct
import sys
import unittest
from unittest.mock import MagicMock, patch

from ai.neural_net import IntentMLP
from ai.search import UITreeNode, astar_plan, bfs_find_ui, dfs_find_ui
from ai.voice import _pcm_to_wav_bytes, transcribe_wav
from dsa.frame_dedup import FrameDeduplicator, compute_dhash, hamming_distance
from dsa.linked_list import DoublyLinkedList
from dsa.priority_queue import MinPriorityQueue
from dsa.queue import Queue
from dsa.stack import Stack


class TestCoreDSAAndAI(unittest.TestCase):
    def test_stack_queue_and_doubly_linked_list(self) -> None:
        st: Stack[str] = Stack()
        st.push("a")
        st.push("b")
        self.assertEqual(st.pop(), "b")
        self.assertEqual(st.pop(), "a")

        q: Queue[int] = Queue()
        q.enqueue(10)
        q.enqueue(20)
        self.assertEqual(q.dequeue(), 10)
        self.assertEqual(q.dequeue(), 20)

        dll: DoublyLinkedList[str] = DoublyLinkedList()
        for item in ("a", "b", "c"):
            dll.append(item)
        self.assertEqual(dll.step_back(), "c")
        self.assertEqual(dll.step_back(), "b")
        self.assertEqual(dll.step_forward(), "b")

    def test_priority_queue_heap_order(self) -> None:
        pq = MinPriorityQueue()
        pq.push(10, "low")
        pq.push(1, "high")
        pq.push(5, "mid")
        self.assertEqual(pq.pop(), (1, "high"))
        self.assertEqual(pq.pop(), (5, "mid"))
        self.assertEqual(pq.pop(), (10, "low"))

    def test_frame_dhash_deduplicator(self) -> None:
        img = [[float(x + y) for x in range(9)] for y in range(8)]
        h1 = compute_dhash(img)
        h2 = compute_dhash(img)
        self.assertEqual(hamming_distance(h1, h2), 0)
        dedup = FrameDeduplicator()
        self.assertFalse(dedup.is_duplicate_matrix(img))
        self.assertTrue(dedup.is_duplicate_matrix(img))

    def test_bfs_dfs_and_astar_search(self) -> None:
        root = UITreeNode(
            "root",
            "Desktop",
            "pane",
            children=[
                UITreeNode("taskbar", "Taskbar", "bar", children=[UITreeNode("chrome", "Chrome", "button")]),
                UITreeNode("explorer", "Explorer", "window", children=[UITreeNode("submit", "Submit", "button")]),
            ],
        )
        bfs_path = bfs_find_ui(root, "submit")
        dfs_path = dfs_find_ui(root, "chrome")
        self.assertIsNotNone(bfs_path)
        self.assertIsNotNone(dfs_path)
        self.assertEqual(bfs_path[-1].name, "Submit")
        self.assertEqual(dfs_path[-1].name, "Chrome")

        plan = astar_plan(
            start_state="idle",
            goal_predicate=lambda s: s == "saved",
            neighbors_fn=lambda s: {
                "idle": [("open", "open_doc", 1.0)],
                "open_doc": [("write", "written", 1.0)],
                "written": [("save", "saved", 1.0)],
            }.get(s, []),
            heuristic_fn=lambda s: 0.0 if s == "saved" else 1.0,
        )
        self.assertEqual(plan, [("open", "open_doc"), ("write", "written"), ("save", "saved")])

    def test_intent_mlp_predicts_command_vs_chat(self) -> None:
        mlp = IntentMLP()
        label, conf = mlp.predict("open notepad and save file")
        self.assertIsInstance(label, str)
        self.assertGreaterEqual(conf, 0.0)
        self.assertLessEqual(conf, 1.0)

    def test_voice_wav_to_float32_bypasses_pyav_metadata_errors(self) -> None:
        samples = [int(8000 * math.sin(2 * math.pi * 440 * i / 16000)) for i in range(1600)]
        pcm = struct.pack(f"<{len(samples)}h", *samples)
        wav_bytes = _pcm_to_wav_bytes(pcm, sample_rate=16000)

        fake_seg = MagicMock()
        fake_seg.text = "open chrome"
        fake_model = MagicMock()
        fake_model.transcribe.return_value = ([fake_seg], MagicMock())

        fake_fw = MagicMock()
        fake_fw.WhisperModel.return_value = fake_model
        fake_np = MagicMock()
        fake_arr = MagicMock()
        fake_arr.size = 1600
        fake_arr.__sub__.return_value = fake_arr
        fake_arr.__mul__.return_value = fake_arr
        fake_np.frombuffer.return_value.astype.return_value.__truediv__.return_value = fake_arr
        fake_np.mean.return_value = 0.0
        fake_np.max.return_value = 0.5
        fake_np.clip.side_effect = lambda a, lo, hi: a
        fake_np.int16 = "int16"
        fake_np.float32 = "float32"

        with patch.dict(sys.modules, {"faster_whisper": fake_fw, "numpy": fake_np}), \
             patch("ai.voice._get_whisper_model", return_value=fake_model):
            text = transcribe_wav(wav_bytes, base_url="", api_key="", language="en")

        self.assertEqual(text, "open chrome")
        called_arg = fake_model.transcribe.call_args.args[0]
        self.assertNotIsInstance(called_arg, str)


if __name__ == "__main__":
    unittest.main()
