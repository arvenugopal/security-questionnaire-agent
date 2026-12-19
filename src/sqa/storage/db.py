"""SQLAlchemy persistence for draft answers, review queue, approved library, and audit log."""

from __future__ import annotations

import json
from datetime import UTC, date, datetime
from typing import Any

from sqlalchemy import Boolean, Column, DateTime, Float, Integer, String, Text, create_engine
from sqlalchemy.orm import declarative_base, sessionmaker

from sqa.models import Citation, DomainTags, DraftAnswer

Base = declarative_base()


class AnswerRow(Base):  # type: ignore[valid-type, misc]
    __tablename__ = "sqa_answers"

    answer_id = Column(String(128), primary_key=True)
    questionnaire_id = Column(String(128), nullable=False, index=True)
    question_id = Column(String(64), nullable=False)
    tenant_id = Column(String(128), nullable=False, index=True)
    question_text = Column(Text, nullable=False)
    location = Column(String(128), nullable=False, default="")
    domains_json = Column(Text, nullable=False, default="{}")
    answer = Column(String(32), nullable=False)
    explanation = Column(Text, nullable=False)
    citations_json = Column(Text, nullable=False, default="[]")
    confidence = Column(Float, nullable=False)
    needs_review = Column(Boolean, nullable=False, default=False)
    review_reasons_json = Column(Text, nullable=False, default="[]")
    model_id = Column(String(128), nullable=False)
    guardrail_status = Column(String(64), nullable=False, default="passed")
    status = Column(String(32), nullable=False, default="auto_drafted")
    reviewer = Column(String(128), nullable=True)
    review_comment = Column(Text, nullable=True)
    final_text = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False)
    updated_at = Column(DateTime(timezone=True), nullable=False)


class ApprovedLibraryRow(Base):  # type: ignore[valid-type, misc]
    __tablename__ = "sqa_approved_library"

    library_id = Column(String(128), primary_key=True)
    tenant_id = Column(String(128), nullable=False, index=True)
    question_text = Column(Text, nullable=False)
    answer = Column(String(32), nullable=False)
    explanation = Column(Text, nullable=False)
    doc_id = Column(String(128), nullable=False)
    section = Column(String(64), nullable=False)
    owner = Column(String(128), nullable=False)
    version = Column(String(32), nullable=False)
    review_date = Column(String(32), nullable=False)
    approved_by = Column(String(128), nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False)


class AuditLogRow(Base):  # type: ignore[valid-type, misc]
    __tablename__ = "sqa_audit_log"

    seq = Column(Integer, primary_key=True, autoincrement=True)
    event_type = Column(String(64), nullable=False)
    tenant_id = Column(String(128), nullable=False, index=True)
    questionnaire_id = Column(String(128), nullable=False)
    question_id = Column(String(64), nullable=False)
    answer_id = Column(String(128), nullable=False)
    sources_json = Column(Text, nullable=False, default="[]")
    model_id = Column(String(128), nullable=False)
    guardrail_status = Column(String(64), nullable=False)
    reviewer = Column(String(128), nullable=True)
    final_text = Column(Text, nullable=False)
    timestamp = Column(String(64), nullable=False)
    prev_hash = Column(String(64), nullable=False)
    entry_hash = Column(String(64), nullable=False)


def _row_to_draft(r: Any) -> DraftAnswer:
    raw_cites = json.loads(r.citations_json)
    citations = [Citation.model_validate(c) for c in raw_cites]
    domains = DomainTags.model_validate(json.loads(r.domains_json))
    reasons = json.loads(r.review_reasons_json)
    return DraftAnswer(
        answer_id=r.answer_id,
        questionnaire_id=r.questionnaire_id,
        question_id=r.question_id,
        tenant_id=r.tenant_id,
        question_text=r.question_text,
        location=r.location,
        domains=domains,
        answer=r.answer,
        explanation=r.explanation,
        citations=citations,
        confidence=r.confidence,
        needs_review=r.needs_review,
        review_reasons=reasons,
        model_id=r.model_id,
        guardrail_status=r.guardrail_status,
        status=r.status,
        reviewer=r.reviewer,
        review_comment=r.review_comment,
        final_text=r.final_text,
        created_at=r.created_at,
        updated_at=r.updated_at,
    )


class DatabaseStore:
    """Repository wrapping SQLAlchemy session management for Postgres or SQLite."""

    def __init__(self, database_url: str = "sqlite:///./sqa_local.db") -> None:
        connect_args = {"check_same_thread": False} if database_url.startswith("sqlite") else {}
        self.engine = create_engine(database_url, connect_args=connect_args, pool_pre_ping=True)
        Base.metadata.create_all(self.engine)
        self.session_factory = sessionmaker(bind=self.engine)

    def save_answer(self, draft: DraftAnswer) -> None:
        with self.session_factory() as session:
            row = AnswerRow(
                answer_id=draft.answer_id,
                questionnaire_id=draft.questionnaire_id,
                question_id=draft.question_id,
                tenant_id=draft.tenant_id,
                question_text=draft.question_text,
                location=draft.location,
                domains_json=draft.domains.model_dump_json(),
                answer=draft.answer,
                explanation=draft.explanation,
                citations_json=json.dumps([c.model_dump(mode="json") for c in draft.citations]),
                confidence=draft.confidence,
                needs_review=draft.needs_review,
                review_reasons_json=json.dumps(draft.review_reasons),
                model_id=draft.model_id,
                guardrail_status=draft.guardrail_status,
                status=draft.status,
                reviewer=draft.reviewer,
                review_comment=draft.review_comment,
                final_text=draft.final_text or draft.explanation,
                created_at=draft.created_at,
                updated_at=draft.updated_at,
            )
            session.merge(row)
            session.commit()

    def get_answer(self, tenant_id: str, answer_id: str) -> DraftAnswer | None:
        with self.session_factory() as session:
            row = (
                session.query(AnswerRow)
                .filter(AnswerRow.tenant_id == tenant_id, AnswerRow.answer_id == answer_id)
                .first()
            )
            return _row_to_draft(row) if row else None

    def list_answers(
        self, tenant_id: str, questionnaire_id: str | None = None
    ) -> list[DraftAnswer]:
        with self.session_factory() as session:
            q = session.query(AnswerRow).filter(AnswerRow.tenant_id == tenant_id)
            if questionnaire_id:
                q = q.filter(AnswerRow.questionnaire_id == questionnaire_id)
            rows = q.order_by(AnswerRow.question_id.asc()).all()
            return [_row_to_draft(r) for r in rows]

    def list_review_queue(
        self, tenant_id: str, reason: str | None = None
    ) -> list[DraftAnswer]:
        with self.session_factory() as session:
            rows = (
                session.query(AnswerRow)
                .filter(AnswerRow.tenant_id == tenant_id, AnswerRow.status == "pending_review")
                .order_by(AnswerRow.confidence.asc())
                .all()
            )
            drafts = [_row_to_draft(r) for r in rows]
        if reason:
            drafts = [d for d in drafts if reason in d.review_reasons]
        return drafts

    def save_approved_library_item(
        self,
        draft: DraftAnswer,
        reviewer: str,
        review_date: date | None = None,
    ) -> str:
        lib_id = f"LIB-{draft.answer_id}"
        doc_id = draft.citations[0].doc_id if draft.citations else "ANSWER-LIB"
        section = draft.citations[0].section if draft.citations else draft.question_id
        version = draft.citations[0].version if draft.citations else "1.0"
        owner = draft.citations[0].owner if draft.citations else reviewer
        rdate = (review_date or datetime.now(UTC).date()).isoformat()
        with self.session_factory() as session:
            row = ApprovedLibraryRow(
                library_id=lib_id,
                tenant_id=draft.tenant_id,
                question_text=draft.question_text,
                answer=draft.answer,
                explanation=draft.final_text or draft.explanation,
                doc_id=doc_id,
                section=section,
                owner=owner,
                version=version,
                review_date=rdate,
                approved_by=reviewer,
                created_at=datetime.now(UTC),
            )
            session.merge(row)
            session.commit()
        return lib_id
