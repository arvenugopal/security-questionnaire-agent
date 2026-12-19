"""Core domain models for Security Questionnaire Agent."""

from __future__ import annotations

from datetime import UTC, date, datetime
from typing import Literal

from pydantic import BaseModel, Field

AnswerValue = Literal["Yes", "No", "Partial", "Abstain"]
AnswerStatus = Literal["auto_drafted", "pending_review", "approved", "edited", "rejected"]
DocType = Literal["policy", "answer_library"]
SourceFormat = Literal["xlsx", "docx", "pdf", "inline"]


class Chunk(BaseModel):
    chunk_id: str
    tenant_id: str
    doc_id: str
    title: str
    doc_type: DocType = "policy"
    section: str
    heading: str = ""
    owner: str
    version: str
    review_date: date
    allowed_roles: list[str] = Field(default_factory=lambda: ["security_reviewer"])
    declared_status: str | None = None
    content: str
    embedding: list[float] = Field(default_factory=list)


class RetrievedChunk(BaseModel):
    chunk: Chunk
    similarity: float


class DomainTags(BaseModel):
    iso27001: list[str] = Field(default_factory=list)
    soc2: list[str] = Field(default_factory=list)
    mas_trm: list[str] = Field(default_factory=list)


class Question(BaseModel):
    question_id: str
    questionnaire_id: str
    source_format: SourceFormat = "inline"
    location: str = ""
    category: str = ""
    original_text: str
    domains: DomainTags = Field(default_factory=DomainTags)


class Citation(BaseModel):
    doc_id: str
    title: str
    section: str
    version: str
    owner: str
    review_date: date
    excerpt: str
    similarity: float


class DraftAnswer(BaseModel):
    answer_id: str
    questionnaire_id: str
    question_id: str
    tenant_id: str
    question_text: str
    location: str = ""
    domains: DomainTags = Field(default_factory=DomainTags)
    answer: AnswerValue
    explanation: str
    citations: list[Citation] = Field(default_factory=list)
    confidence: float = Field(ge=0.0, le=1.0)
    needs_review: bool = False
    review_reasons: list[str] = Field(default_factory=list)
    model_id: str = "mock-deterministic-v1"
    guardrail_status: str = "passed"
    status: AnswerStatus = "auto_drafted"
    reviewer: str | None = None
    review_comment: str | None = None
    final_text: str | None = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class ReviewRequest(BaseModel):
    action: Literal["approve", "edit", "reject"]
    reviewer: str
    edited_answer: AnswerValue | None = None
    edited_explanation: str | None = None
    comment: str = ""


class GapItem(BaseModel):
    question_id: str
    question_text: str
    answer: AnswerValue
    reasons: list[str]
    priority: Literal["high", "medium", "low"]
    owner: str
    cited_doc: str
    recommendation: str


class AuditEntry(BaseModel):
    seq: int
    event_type: str
    tenant_id: str
    questionnaire_id: str
    question_id: str
    answer_id: str
    sources_used: list[str]
    model_id: str
    guardrail_status: str
    reviewer: str | None
    final_text: str
    timestamp: str
    prev_hash: str
    entry_hash: str
