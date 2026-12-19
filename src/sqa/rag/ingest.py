"""Policy Markdown and approved answer library loader with metadata extraction."""

from __future__ import annotations

import json
import re
from datetime import date
from pathlib import Path

import yaml

from sqa.models import Chunk
from sqa.rag.embeddings import Embedder

FRONTMATTER_RE = re.compile(r"^---\s*\n(.*?)\n---\s*\n", re.DOTALL)
SECTION_RE = re.compile(r"^##\s+([0-9]+(?:\.[0-9]+)*)\s+(.+)$", re.MULTILINE)
STATUS_RE = re.compile(r"Status:\s*(Yes|No|Partial)\b\.?", re.IGNORECASE)


def _parse_frontmatter(raw: str) -> tuple[dict, str]:
    match = FRONTMATTER_RE.match(raw)
    if not match:
        return {}, raw
    meta = yaml.safe_load(match.group(1)) or {}
    body = raw[match.end() :]
    return (meta if isinstance(meta, dict) else {}), body


def load_policy_file(path: Path, embedder: Embedder) -> list[Chunk]:
    raw = path.read_text(encoding="utf-8")
    meta, body = _parse_frontmatter(raw)
    doc_id = str(meta.get("doc_id", path.stem.upper()))
    tenant_id = str(meta.get("tenant_id", "tenant-acme"))
    title = str(meta.get("title", path.stem))
    owner = str(meta.get("owner", "Security Team"))
    version = str(meta.get("version", "1.0"))
    review_raw = str(meta.get("review_date", "2026-01-01"))
    review_date = date.fromisoformat(review_raw)
    allowed_roles = [str(r) for r in meta.get("allowed_roles", ["security_reviewer"])]

    matches = list(SECTION_RE.finditer(body))
    chunks: list[Chunk] = []
    for idx, match in enumerate(matches):
        section_id = match.group(1).strip()
        heading = match.group(2).strip()
        start = match.end()
        end = matches[idx + 1].start() if idx + 1 < len(matches) else len(body)
        text = body[start:end].strip()
        status_match = STATUS_RE.search(text)
        declared_status = status_match.group(1).capitalize() if status_match else None
        embed_text = f"{title} {heading} {text}"
        chunks.append(
            Chunk(
                chunk_id=f"{tenant_id}:{doc_id}:{section_id}",
                tenant_id=tenant_id,
                doc_id=doc_id,
                title=title,
                doc_type="policy",
                section=section_id,
                heading=heading,
                owner=owner,
                version=version,
                review_date=review_date,
                allowed_roles=allowed_roles,
                declared_status=declared_status,
                content=text,
                embedding=embedder.embed(embed_text),
            )
        )
    return chunks


def load_policy_directory(directory: Path, embedder: Embedder) -> list[Chunk]:
    chunks: list[Chunk] = []
    for path in sorted(directory.glob("*.md")):
        chunks.extend(load_policy_file(path, embedder))
    return chunks


def load_answer_library(path: Path, embedder: Embedder) -> list[Chunk]:
    if not path.exists():
        return []
    records = json.loads(path.read_text(encoding="utf-8"))
    chunks: list[Chunk] = []
    for rec in records:
        content = f"Q: {rec['question_text']} A: {rec['explanation']} Status: {rec['answer']}."
        chunks.append(
            Chunk(
                chunk_id=f"{rec['tenant_id']}:LIB:{rec['answer_id']}",
                tenant_id=str(rec["tenant_id"]),
                doc_id=str(rec.get("doc_id", "ANSWER-LIB")),
                title="Approved Answer Library",
                doc_type="answer_library",
                section=str(rec.get("section", rec["answer_id"])),
                heading=str(rec["question_text"])[:80],
                owner=str(rec.get("owner", "Security Review Team")),
                version=str(rec.get("version", "1.0")),
                review_date=date.fromisoformat(str(rec.get("review_date", "2026-06-01"))),
                allowed_roles=[str(r) for r in rec.get("allowed_roles", ["security_reviewer"])],
                declared_status=str(rec["answer"]).capitalize(),
                content=content,
                embedding=embedder.embed(content),
            )
        )
    return chunks
