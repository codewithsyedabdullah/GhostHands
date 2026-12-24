"""Pure-Python Multi-Layer Perceptron (MLP) Neural Network Intent Classifier.

Zero external ML dependencies — implements:
- Bag-of-words / character n-gram vectorizer
- Dense layers with ReLU hidden activation & Softmax output
- Cross-entropy loss & backpropagation with SGD
- Used live by GhostHands to classify English/Hindi/Hinglish desktop intents offline!
"""

from __future__ import annotations

import math
import random

DEFAULT_TRAINING_DATA: list[tuple[str, str]] = [
    # open_app
    ("open notepad", "open_app"), ("notepad kholo", "open_app"), ("launch calculator", "open_app"),
    ("open chrome", "open_app"), ("chrome kholo", "open_app"), ("start vscode", "open_app"),
    ("open file explorer", "open_app"), ("open paint", "open_app"), ("calculator khol do", "open_app"),
    # open_url / web
    ("open youtube", "open_url"), ("youtube kholo", "open_url"), ("go to github.com", "open_url"),
    ("search google for python", "web_search"), ("youtube par lofi music search karo", "youtube_search"),
    ("play music on youtube", "youtube_search"), ("search youtube for dsa tutorials", "youtube_search"),
    # scroll
    ("scroll down", "scroll"), ("scroll up", "scroll"), ("neeche karo", "scroll"),
    ("upar karo", "scroll"), ("page down", "scroll"), ("is page ko neeche scroll karo", "scroll"),
    # type / press
    ("type hello world", "type"), ("write a note", "type"), ("likho kal meeting hai", "type"),
    ("press enter", "press"), ("new tab", "press"), ("close tab", "press"), ("copy this", "press"),
    # click / ui
    ("click search button", "click"), ("click submit", "click"), ("show numbers", "show_numbers"),
    ("numbers dikhao", "show_numbers"),
    # control
    ("stop", "stop"), ("ruko", "stop"), ("stop listening", "stop"), ("go to sleep", "stop"),
    ("help", "help"), ("what can you do", "help"), ("tum kya kar sakte ho", "help"),
]


def _tokenize(text: str) -> list[str]:
    cleaned = "".join(ch if ch.isalnum() else " " for ch in text.casefold())
    return [t for t in cleaned.split() if t]


def _softmax(logits: list[float]) -> list[float]:
    m = max(logits)
    exps = [math.exp(x - m) for x in logits]
    s = sum(exps) or 1.0
    return [e / s for e in exps]


class IntentMLP:
    """2-layer Neural Network (Input -> ReLU Hidden -> Softmax Classes) trained via backprop."""

    def __init__(self, hidden_size: int = 16, seed: int = 42) -> None:
        self.hidden_size = hidden_size
        self.rng = random.Random(seed)
        self.vocab: dict[str, int] = {}
        self.labels: list[str] = []
        self.w1: list[list[float]] = []
        self.b1: list[float] = []
        self.w2: list[list[float]] = []
        self.b2: list[float] = []
        self.trained = False

    def _encode(self, text: str) -> list[float]:
        vec = [0.0] * len(self.vocab)
        for tok in _tokenize(text):
            idx = self.vocab.get(tok)
            if idx is not None:
                vec[idx] = 1.0
        return vec

    def train(
        self,
        samples: list[tuple[str, str]] = DEFAULT_TRAINING_DATA,
        epochs: int = 120,
        lr: float = 0.15,
    ) -> float:
        vocab_set = set()
        label_set = set()
        for text, lbl in samples:
            vocab_set.update(_tokenize(text))
            label_set.add(lbl)
        self.vocab = {tok: i for i, tok in enumerate(sorted(vocab_set))}
        self.labels = sorted(label_set)
        in_sz = len(self.vocab)
        out_sz = len(self.labels)
        label_to_idx = {label: i for i, label in enumerate(self.labels)}

        scale1 = math.sqrt(2.0 / max(1, in_sz))
        scale2 = math.sqrt(2.0 / max(1, self.hidden_size))
        self.w1 = [[self.rng.gauss(0, scale1) for _ in range(in_sz)] for _ in range(self.hidden_size)]
        self.b1 = [0.0] * self.hidden_size
        self.w2 = [[self.rng.gauss(0, scale2) for _ in range(self.hidden_size)] for _ in range(out_sz)]
        self.b2 = [0.0] * out_sz

        final_loss = 0.0
        for _ in range(epochs):
            total_loss = 0.0
            for text, lbl in samples:
                x = self._encode(text)
                y = label_to_idx[lbl]
                # Forward pass
                h_pre = [sum(self.w1[j][i] * x[i] for i in range(in_sz)) + self.b1[j] for j in range(self.hidden_size)]
                h = [v if v > 0.0 else 0.0 for v in h_pre]
                logits = [sum(self.w2[k][j] * h[j] for j in range(self.hidden_size)) + self.b2[k] for k in range(out_sz)]
                probs = _softmax(logits)
                total_loss += -math.log(max(1e-9, probs[y]))

                # Backward pass
                dlogits = list(probs)
                dlogits[y] -= 1.0
                dh = [sum(self.w2[k][j] * dlogits[k] for k in range(out_sz)) for j in range(self.hidden_size)]
                dh_pre = [dh[j] if h_pre[j] > 0.0 else 0.0 for j in range(self.hidden_size)]

                for k in range(out_sz):
                    self.b2[k] -= lr * dlogits[k]
                    for j in range(self.hidden_size):
                        self.w2[k][j] -= lr * dlogits[k] * h[j]
                for j in range(self.hidden_size):
                    if dh_pre[j] == 0.0:
                        continue
                    self.b1[j] -= lr * dh_pre[j]
                    for i in range(in_sz):
                        if x[i] != 0.0:
                            self.w1[j][i] -= lr * dh_pre[j] * x[i]
            final_loss = total_loss / max(1, len(samples))

        self.trained = True
        return final_loss

    def predict(self, text: str) -> tuple[str, float]:
        if not self.trained:
            self.train()
        x = self._encode(text)
        h = [max(0.0, sum(self.w1[j][i] * x[i] for i in range(len(self.vocab))) + self.b1[j]) for j in range(self.hidden_size)]
        logits = [sum(self.w2[k][j] * h[j] for j in range(self.hidden_size)) + self.b2[k] for k in range(len(self.labels))]
        probs = _softmax(logits)
        best_i = max(range(len(probs)), key=lambda i: probs[i])
        return self.labels[best_i], probs[best_i]
