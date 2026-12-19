"""Deterministic local 384-dim embedder and optional Bedrock Titan embedder."""

from __future__ import annotations

import hashlib
import json
import math
import re
from typing import Protocol

STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by", "can", "do", "does", "for",
    "from", "has", "have", "in", "into", "is", "it", "its", "of", "on", "or",
    "our", "such", "that", "the", "their", "them", "this", "to", "under", "was",
    "were", "what", "which", "who", "with", "within", "you", "your", "must",
    "company", "organization", "acme", "fintech", "please", "describe", "whether",
}

TOKEN_RE = re.compile(r"[a-z0-9][a-z0-9.\-]*")


def _stem(tok: str) -> str:
    if len(tok) <= 4:
        return tok
    for suffix in ("ation", "ment", "ness", "able", "ible", "ing", "ies", "ied", "ers", "ed", "es", "s"):
        if tok.endswith(suffix) and len(tok) - len(suffix) >= 3:
            base = tok[: -len(suffix)]
            if suffix in ("ies", "ied"):
                return base + "y"
            return base
    return tok


def tokenize(text: str) -> list[str]:
    raw = TOKEN_RE.findall(text.lower())
    out: list[str] = []
    for tok in raw:
        if tok in STOPWORDS or len(tok) < 2:
            continue
        out.append(_stem(tok))
    return out


class Embedder(Protocol):
    dim: int

    def embed(self, text: str) -> list[float]: ...


class LocalHashEmbedder:
    """Deterministic feature-hashing embedder producing unit-normalized vectors."""

    def __init__(self, dim: int = 384) -> None:
        self.dim = dim

    def _add(self, vec: list[float], feature: str, weight: float) -> None:
        digest = hashlib.blake2b(feature.encode("utf-8"), digest_size=8).digest()
        idx = int.from_bytes(digest[:4], "little") % self.dim
        sign = 1.0 if (digest[4] & 1) == 0 else -1.0
        vec[idx] += sign * weight

    def embed(self, text: str) -> list[float]:
        vec = [0.0] * self.dim
        toks = tokenize(text)
        if not toks:
            return vec
        for tok in toks:
            self._add(vec, f"w:{tok}", 2.0)
            if any(ch.isdigit() for ch in tok):
                self._add(vec, f"n:{tok}", 1.5)
        for i in range(len(toks) - 1):
            self._add(vec, f"bg:{toks[i]}_{toks[i + 1]}", 1.2)
        norm = math.sqrt(sum(v * v for v in vec))
        if norm > 0.0:
            vec = [v / norm for v in vec]
        return vec


class BedrockTitanEmbedder:
    """Optional Amazon Bedrock Titan Text Embeddings v2 wrapper."""

    def __init__(self, region: str = "ap-southeast-1", dim: int = 384) -> None:
        import boto3

        self.dim = dim
        self._client = boto3.client("bedrock-runtime", region_name=region)
        self._model_id = "amazon.titan-embed-text-v2:0"

    def embed(self, text: str) -> list[float]:
        body = json.dumps({"inputText": text, "dimensions": self.dim, "normalize": True})
        resp = self._client.invoke_model(modelId=self._model_id, body=body)
        payload = json.loads(resp["body"].read())
        return [float(x) for x in payload["embedding"]]


def cosine_similarity(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0.0 or nb == 0.0:
        return 0.0
    return float(dot / (na * nb))


def token_overlap_score(query: str, text: str) -> float:
    q_toks = set(tokenize(query))
    t_toks = set(tokenize(text))
    if not q_toks or not t_toks:
        return 0.0
    overlap = len(q_toks & t_toks)
    return float(overlap / len(q_toks))
