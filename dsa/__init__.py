"""Pure Data Structures & Algorithms package (zero AI/UI dependencies)."""

from dsa.bezier_path import Point, TimedPoint, WheelStep, human_path, minimum_jerk, wheel_path
from dsa.bounding_box import BarBounds, Rect
from dsa.frame_dedup import FrameDeduplicator, compute_dhash, hamming_distance
from dsa.graph import TaskDAG, cubic_bezier_points
from dsa.levenshtein import best_fuzzy_match, edit_distance
from dsa.linked_list import DoublyLinkedList, ListNode
from dsa.lru_cache import LRUCache
from dsa.priority_queue import MinPriorityQueue
from dsa.queue import Queue
from dsa.ring_buffer import RingBuffer
from dsa.stack import Stack
from dsa.trie import PrefixTrie

__all__ = [
    "BarBounds",
    "DoublyLinkedList",
    "FrameDeduplicator",
    "LRUCache",
    "ListNode",
    "MinPriorityQueue",
    "Point",
    "PrefixTrie",
    "Queue",
    "Rect",
    "RingBuffer",
    "Stack",
    "TaskDAG",
    "TimedPoint",
    "WheelStep",
    "best_fuzzy_match",
    "compute_dhash",
    "cubic_bezier_points",
    "edit_distance",
    "hamming_distance",
    "human_path",
    "minimum_jerk",
    "wheel_path",
]
