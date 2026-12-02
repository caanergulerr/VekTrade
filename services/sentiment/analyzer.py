"""Metin duygu analizi.

- `TransformerSentiment`: HuggingFace RoBERTa modeli (varsayılan `cardiffnlp/twitter-roberta-base-sentiment-latest`,
  makaledeki RoBERTa yaklaşımı). Skor = P(pozitif) - P(negatif) ∈ [-1, 1].
- `LexiconSentiment`: Model indirilemediğinde/torch yokken kullanılan hafif finansal sözlük analizcisi.
"""
from __future__ import annotations

import logging
import re
from abc import ABC, abstractmethod

log = logging.getLogger(__name__)


class SentimentAnalyzer(ABC):
    name: str = "base"

    @abstractmethod
    def score_batch(self, texts: list[str]) -> list[float]: ...

    def score(self, text: str) -> float:
        return self.score_batch([text])[0]


class TransformerSentiment(SentimentAnalyzer):
    def __init__(self, model_name: str):
        from transformers import pipeline

        self.name = model_name
        self.pipe = pipeline("text-classification", model=model_name, tokenizer=model_name, top_k=None,
                             truncation=True, max_length=256)

    @staticmethod
    def _to_score(preds: list[dict]) -> float:
        probs = {p["label"].lower(): float(p["score"]) for p in preds}
        pos = probs.get("positive", probs.get("label_2", 0.0))
        neg = probs.get("negative", probs.get("label_0", 0.0))
        return round(pos - neg, 4)

    def score_batch(self, texts: list[str]) -> list[float]:
        if not texts:
            return []
        out = self.pipe(texts, batch_size=16)
        return [self._to_score(p) for p in out]


_POS = {
    "surge", "surges", "soar", "soars", "rally", "rallies", "gain", "gains", "bull", "bullish", "record", "high",
    "highs", "rise", "rises", "jump", "jumps", "approve", "approved", "approval", "adoption", "inflow", "inflows",
    "breakout", "upgrade", "partnership", "launch", "boost", "recover", "recovery", "growth", "outperform", "buy",
}
_NEG = {
    "crash", "crashes", "plunge", "plunges", "drop", "drops", "fall", "falls", "bear", "bearish", "low", "lows",
    "hack", "hacked", "exploit", "lawsuit", "sue", "sues", "ban", "bans", "fraud", "scam", "outflow", "outflows",
    "liquidation", "liquidations", "decline", "declines", "selloff", "sell-off", "fear", "risk", "warning", "dump",
    "reject", "rejected", "loss", "losses", "slump", "tumble", "tumbles",
}
_WORD = re.compile(r"[a-z\-]+")


class LexiconSentiment(SentimentAnalyzer):
    name = "lexicon"

    def score_batch(self, texts: list[str]) -> list[float]:
        scores = []
        for t in texts:
            words = _WORD.findall(t.lower())
            pos = sum(w in _POS for w in words)
            neg = sum(w in _NEG for w in words)
            scores.append(0.0 if pos + neg == 0 else round((pos - neg) / (pos + neg), 4))
        return scores


def create_analyzer(backend: str = "auto", model_name: str = "") -> SentimentAnalyzer:
    if backend in ("auto", "transformers"):
        try:
            analyzer = TransformerSentiment(model_name)
            log.info("Duygu analizi: %s", model_name)
            return analyzer
        except Exception as exc:  # noqa: BLE001
            if backend == "transformers":
                raise
            log.warning("Transformer modeli yüklenemedi (%s); sözlük tabanlı analizci kullanılacak.", exc)
    log.info("Duygu analizi: sözlük tabanlı")
    return LexiconSentiment()
