"""Permission-aware vector store implementations (LocalVectorStore and PgVectorStore)."""

from __future__ import annotations

from datetime import date
from typing import Protocol

from sqa.models import Chunk, RetrievedChunk
from sqa.rag.embeddings import Embedder, cosine_similarity, token_overlap_score


class VectorStore(Protocol):
    def upsert(self, chunks: list[Chunk]) -> int: ...

    def search(
        self,
        query: str,
        tenant_id: str,
        role: str,
        top_k: int = 4,
    ) -> list[RetrievedChunk]: ...

    def count(self, tenant_id: str | None = None) -> int: ...


def _hybrid_score(query: str, q_vec: list[float], chunk: Chunk) -> float:
    vec_sim = cosine_similarity(q_vec, chunk.embedding)
    lex_sim = token_overlap_score(query, f"{chunk.title} {chunk.heading} {chunk.content}")
    # Weighted hybrid score keeps retrieval crisp for both short control phrases and full questions.
    return float(max(0.0, min(1.0, 0.55 * vec_sim + 0.45 * lex_sim)))


class LocalVectorStore:
    """In-memory tenant- and role-scoped vector store for unit tests and offline CLI runs."""

    def __init__(self, embedder: Embedder) -> None:
        self.embedder = embedder
        self._chunks: dict[str, Chunk] = {}

    def upsert(self, chunks: list[Chunk]) -> int:
        for chunk in chunks:
            if not chunk.embedding:
                chunk = chunk.model_copy(
                    update={"embedding": self.embedder.embed(f"{chunk.title} {chunk.heading} {chunk.content}")}
                )
            self._chunks[chunk.chunk_id] = chunk
        return len(chunks)

    def search(
        self,
        query: str,
        tenant_id: str,
        role: str,
        top_k: int = 4,
    ) -> list[RetrievedChunk]:
        q_vec = self.embedder.embed(query)
        scored: list[RetrievedChunk] = []
        for chunk in self._chunks.values():
            if chunk.tenant_id != tenant_id:
                continue
            if role not in chunk.allowed_roles:
                continue
            sim = _hybrid_score(query, q_vec, chunk)
            scored.append(RetrievedChunk(chunk=chunk, similarity=sim))
        scored.sort(key=lambda r: r.similarity, reverse=True)
        return scored[:top_k]

    def count(self, tenant_id: str | None = None) -> int:
        if tenant_id is None:
            return len(self._chunks)
        return sum(1 for c in self._chunks.values() if c.tenant_id == tenant_id)


class PgVectorStore:
    """PostgreSQL + pgvector tenant- and role-scoped store used in Docker Compose and AWS Aurora."""

    def __init__(self, database_url: str, embedder: Embedder, dim: int = 384) -> None:
        from pgvector.sqlalchemy import Vector
        from sqlalchemy import ARRAY, Column, Date, String, Text, create_engine, text
        from sqlalchemy.orm import declarative_base, sessionmaker

        self.embedder = embedder
        self.dim = dim
        self.engine = create_engine(database_url, pool_pre_ping=True)
        Base = declarative_base()

        from typing import Any

        class RagChunkRow(Base):  # type: ignore[valid-type, misc]
            __tablename__ = "rag_chunks"
            chunk_id = Column(String(256), primary_key=True)
            tenant_id = Column(String(128), nullable=False, index=True)
            doc_id = Column(String(128), nullable=False)
            title = Column(String(256), nullable=False)
            doc_type = Column(String(64), nullable=False)
            section = Column(String(64), nullable=False)
            heading = Column(String(256), nullable=False, default="")
            owner = Column(String(128), nullable=False)
            version = Column(String(32), nullable=False)
            review_date = Column(Date, nullable=False)
            allowed_roles: Any = Column(ARRAY(String), nullable=False)
            declared_status = Column(String(32), nullable=True)
            content = Column(Text, nullable=False)
            embedding = Column(Vector(dim), nullable=False)

        with self.engine.begin() as conn:
            conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
        Base.metadata.create_all(self.engine)
        self._row_cls: Any = RagChunkRow
        self._session_factory = sessionmaker(bind=self.engine)

    def upsert(self, chunks: list[Chunk]) -> int:
        with self._session_factory() as session:
            for chunk in chunks:
                emb = chunk.embedding or self.embedder.embed(
                    f"{chunk.title} {chunk.heading} {chunk.content}"
                )
                row = self._row_cls(
                    chunk_id=chunk.chunk_id,
                    tenant_id=chunk.tenant_id,
                    doc_id=chunk.doc_id,
                    title=chunk.title,
                    doc_type=chunk.doc_type,
                    section=chunk.section,
                    heading=chunk.heading,
                    owner=chunk.owner,
                    version=chunk.version,
                    review_date=chunk.review_date,
                    allowed_roles=chunk.allowed_roles,
                    declared_status=chunk.declared_status,
                    content=chunk.content,
                    embedding=emb,
                )
                session.merge(row)
            session.commit()
        return len(chunks)

    def search(
        self,
        query: str,
        tenant_id: str,
        role: str,
        top_k: int = 4,
    ) -> list[RetrievedChunk]:
        q_vec = self.embedder.embed(query)
        with self._session_factory() as session:
            rows = (
                session.query(self._row_cls)
                .filter(self._row_cls.tenant_id == tenant_id)
                .filter(self._row_cls.allowed_roles.any(role))
                .order_by(self._row_cls.embedding.cosine_distance(q_vec))
                .limit(max(top_k * 3, 12))
                .all()
            )
            scored: list[RetrievedChunk] = []
            for r in rows:
                chunk = Chunk(
                    chunk_id=str(r.chunk_id),
                    tenant_id=str(r.tenant_id),
                    doc_id=str(r.doc_id),
                    title=str(r.title),
                    doc_type=str(r.doc_type),  # type: ignore[arg-type]
                    section=str(r.section),
                    heading=str(r.heading),
                    owner=str(r.owner),
                    version=str(r.version),
                    review_date=r.review_date if isinstance(r.review_date, date) else date.fromisoformat(str(r.review_date)),
                    allowed_roles=list(r.allowed_roles),
                    declared_status=str(r.declared_status) if r.declared_status is not None else None,
                    content=str(r.content),
                    embedding=[float(x) for x in r.embedding],
                )
                scored.append(
                    RetrievedChunk(chunk=chunk, similarity=_hybrid_score(query, q_vec, chunk))
                )
        scored.sort(key=lambda r: r.similarity, reverse=True)
        return scored[:top_k]

    def count(self, tenant_id: str | None = None) -> int:
        with self._session_factory() as session:
            q = session.query(self._row_cls)
            if tenant_id is not None:
                q = q.filter(self._row_cls.tenant_id == tenant_id)
            return int(q.count())
