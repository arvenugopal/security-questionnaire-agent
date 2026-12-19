"""LangGraph workflow orchestrating classification, guardrails, RAG, conflict/staleness checks, drafting, confidence routing, and audit."""

from __future__ import annotations

from datetime import date
from typing import TypedDict
from uuid import uuid4

from langgraph.graph import END, StateGraph

from sqa.config import AppConfig
from sqa.llm.gateway import ModelGateway
from sqa.models import (
    AnswerStatus,
    AnswerValue,
    Citation,
    DomainTags,
    DraftAnswer,
    Question,
    RetrievedChunk,
)
from sqa.parsers.questionnaire import classify_question
from sqa.rag.embeddings import tokenize
from sqa.rag.store import VectorStore
from sqa.storage.audit import AuditLogger
from sqa.storage.db import DatabaseStore

# Shared key terms strongly indicating overlapping security control topics across two sources.
CONFLICT_TOPIC_CLUSTERS: list[set[str]] = [
    {"mfa", "remote", "admin", "administrat", "vpn", "jump", "password", "multi-factor"},
    {"tls", "1.1", "legacy", "cipher", "webhook", "gateway", "protocol"},
]


class QAState(TypedDict, total=False):
    question: Question
    tenant_id: str
    role: str
    sanitized_text: str
    domains: DomainTags
    guardrail_blocked: bool
    guardrail_flagged: bool
    guardrail_status: str
    guardrail_findings: list[str]
    retrieved: list[RetrievedChunk]
    candidates: list[RetrievedChunk]
    no_source: bool
    conflict_detected: bool
    stale_detected: bool
    answer: AnswerValue
    explanation: str
    citations: list[Citation]
    model_id: str
    confidence: float
    review_reasons: list[str]
    needs_review: bool
    status: AnswerStatus
    draft: DraftAnswer


def detect_conflict(retrieved: list[RetrievedChunk], query: str, min_sim: float) -> bool:
    if len(retrieved) < 2 or retrieved[0].similarity < min_sim:
        return False
    secondary_floor = min(min_sim, 0.14)
    relevant = [retrieved[0]] + [r for r in retrieved[1:] if r.similarity >= secondary_floor]
    if len(relevant) < 2:
        return False
    q_toks = set(tokenize(query))
    for i in range(len(relevant)):
        for j in range(i + 1, len(relevant)):
            a, b = relevant[i].chunk, relevant[j].chunk
            if a.doc_id == b.doc_id:
                continue
            if not a.declared_status or not b.declared_status:
                continue
            if a.declared_status == b.declared_status:
                continue
            a_toks = set(tokenize(f"{a.heading} {a.content}"))
            b_toks = set(tokenize(f"{b.heading} {b.content}"))
            shared = a_toks & b_toks
            for cluster in CONFLICT_TOPIC_CLUSTERS:
                if len(shared & cluster) >= 2 and len(q_toks & cluster) >= 1:
                    return True
    return False


def detect_stale(retrieved: list[RetrievedChunk], reference_date: date, stale_days: int) -> bool:
    if not retrieved:
        return False
    # Check primary retrieved source and any high-confidence conflicting source.
    for item in retrieved[:2]:
        if item.similarity < 0.28:
            continue
        if (reference_date - item.chunk.review_date).days > stale_days:
            return True
    return False


class QuestionnaireAgent:
    """Runs the 6-stage LangGraph security questionnaire workflow."""

    def __init__(
        self,
        *,
        config: AppConfig,
        store: VectorStore,
        gateway: ModelGateway,
        db: DatabaseStore | None = None,
        audit: AuditLogger | None = None,
    ) -> None:
        self.config = config
        self.store = store
        self.gateway = gateway
        self.db = db
        self.audit = audit
        self.graph = self._build_graph()

    def _build_graph(self):
        builder = StateGraph(QAState)
        builder.add_node("classify", self._node_classify)
        builder.add_node("input_guardrail", self._node_input_guardrail)
        builder.add_node("retrieve", self._node_retrieve)
        builder.add_node("check_evidence", self._node_check_evidence)
        builder.add_node("draft", self._node_draft)
        builder.add_node("score_and_route", self._node_score_and_route)
        builder.add_node("finalize", self._node_finalize)

        builder.set_entry_point("classify")
        builder.add_edge("classify", "input_guardrail")
        builder.add_edge("input_guardrail", "retrieve")
        builder.add_edge("retrieve", "check_evidence")
        builder.add_edge("check_evidence", "draft")
        builder.add_edge("draft", "score_and_route")
        builder.add_edge("score_and_route", "finalize")
        builder.add_edge("finalize", END)
        return builder.compile()

    def _node_classify(self, state: QAState) -> dict:
        q = state["question"]
        domains = q.domains if (q.domains.iso27001 or q.domains.soc2 or q.domains.mas_trm) else classify_question(q.original_text)
        return {"domains": domains}

    def _node_input_guardrail(self, state: QAState) -> dict:
        res = self.gateway.check_input_guardrail(state["question"].original_text)
        return {
            "sanitized_text": res.sanitized_text,
            "guardrail_blocked": res.blocked,
            "guardrail_flagged": res.blocked or res.pii_redacted,
            "guardrail_status": res.status,
            "guardrail_findings": res.findings,
        }

    def _node_retrieve(self, state: QAState) -> dict:
        if state.get("guardrail_blocked"):
            return {"retrieved": [], "candidates": [], "no_source": True}
        hits = self.store.search(
            query=state["sanitized_text"],
            tenant_id=state["tenant_id"],
            role=state["role"],
            top_k=self.config.rag.top_k,
        )
        min_sim = self.config.rag.min_similarity
        filtered = [h for h in hits if h.similarity >= min_sim]
        return {"retrieved": filtered, "candidates": hits, "no_source": len(filtered) == 0}

    def _node_check_evidence(self, state: QAState) -> dict:
        if state.get("guardrail_blocked") or state.get("no_source"):
            return {"conflict_detected": False, "stale_detected": False}
        retrieved = state["retrieved"]
        candidates = state.get("candidates", retrieved)
        conflict = detect_conflict(candidates, state["sanitized_text"], self.config.rag.min_similarity)
        stale = detect_stale(retrieved, self.config.reference_date, self.config.rag.stale_policy_days)
        return {"conflict_detected": conflict, "stale_detected": stale}

    def _node_draft(self, state: QAState) -> dict:
        if state.get("guardrail_blocked"):
            return {
                "answer": "Abstain",
                "explanation": "Request blocked by input guardrail due to detected prompt injection attempt. Routed for security review.",
                "citations": [],
                "model_id": "guardrail-block",
            }
        if state.get("no_source"):
            return {
                "answer": "Abstain",
                "explanation": "No approved policy or answer library source meets the grounding threshold. Cannot answer without inventing a control.",
                "citations": [],
                "model_id": "mock-deterministic-v1" if self.gateway.mode == "mock" else self.gateway.bedrock_model_id,
            }
        res = self.gateway.synthesize_answer(
            question=state["sanitized_text"],
            retrieved=state["retrieved"],
            conflict_detected=state.get("conflict_detected", False),
        )
        return {
            "answer": res.answer,
            "explanation": res.explanation,
            "citations": res.citations,
            "model_id": res.model_id,
        }

    def _node_score_and_route(self, state: QAState) -> dict:
        reasons: list[str] = []
        cfg = self.config.confidence
        w = cfg.weights

        if state.get("guardrail_flagged"):
            reasons.append("guardrail_flagged")

        if state.get("guardrail_blocked"):
            return {
                "confidence": 0.0,
                "review_reasons": reasons,
                "needs_review": True,
                "status": "pending_review",
            }

        if state.get("no_source"):
            reasons.append("no_source")
            return {
                "confidence": 0.0,
                "review_reasons": reasons,
                "needs_review": True,
                "status": "pending_review",
            }

        retrieved = state["retrieved"]
        top_sim = retrieved[0].similarity
        # Grounding overlap scales cleanly once similarity clears threshold.
        citation_overlap = min(1.0, top_sim * 1.45) if state.get("citations") else 0.0
        freshness = 0.25 if state.get("stale_detected") else 1.0
        consensus = 0.0 if state.get("conflict_detected") else 1.0

        score = (
            w.similarity * min(1.0, top_sim * 1.35)
            + w.citation_overlap * citation_overlap
            + w.freshness * freshness
            + w.consensus * consensus
        )

        if state.get("stale_detected"):
            reasons.append("stale_policy")
            score -= cfg.stale_penalty

        if state.get("conflict_detected"):
            reasons.append("conflicting_sources")
            score = min(score, cfg.conflict_cap)

        score = round(max(0.0, min(1.0, score)), 3)

        if score < cfg.review_threshold and not reasons:
            reasons.append("low_confidence")

        needs_review = bool(reasons) or score < cfg.review_threshold
        status: AnswerStatus = "pending_review" if needs_review else "auto_drafted"
        return {
            "confidence": score,
            "review_reasons": reasons,
            "needs_review": needs_review,
            "status": status,
        }

    def _node_finalize(self, state: QAState) -> dict:
        q = state["question"]
        answer_id = f"ANS-{q.questionnaire_id}-{q.question_id}-{uuid4().hex[:6]}"
        draft = DraftAnswer(
            answer_id=answer_id,
            questionnaire_id=q.questionnaire_id,
            question_id=q.question_id,
            tenant_id=state["tenant_id"],
            question_text=state["sanitized_text"],
            location=q.location,
            domains=state["domains"],
            answer=state["answer"],
            explanation=state["explanation"],
            citations=state["citations"],
            confidence=state["confidence"],
            needs_review=state["needs_review"],
            review_reasons=state["review_reasons"],
            model_id=state["model_id"],
            guardrail_status=state["guardrail_status"],
            status=state["status"],
            final_text=state["explanation"],
        )
        if self.db is not None:
            self.db.save_answer(draft)
        if self.audit is not None:
            self.audit.append(
                event_type="answer_drafted",
                tenant_id=draft.tenant_id,
                questionnaire_id=draft.questionnaire_id,
                question_id=draft.question_id,
                answer_id=draft.answer_id,
                sources_used=[f"{c.doc_id}:{c.section}@{c.version}" for c in draft.citations],
                model_id=draft.model_id,
                guardrail_status=draft.guardrail_status,
                reviewer=None,
                final_text=f"[{draft.answer}] {draft.explanation}",
            )
        return {"draft": draft}

    def answer_question(
        self,
        question: Question,
        tenant_id: str = "tenant-acme",
        role: str = "security_reviewer",
    ) -> DraftAnswer:
        result = self.graph.invoke({"question": question, "tenant_id": tenant_id, "role": role})
        draft: DraftAnswer = result["draft"]
        return draft

    def run_questionnaire(
        self,
        questions: list[Question],
        tenant_id: str = "tenant-acme",
        role: str = "security_reviewer",
    ) -> list[DraftAnswer]:
        return [self.answer_question(q, tenant_id=tenant_id, role=role) for q in questions]
