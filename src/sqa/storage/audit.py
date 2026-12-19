"""Tamper-evident SHA-256 hash-chained audit logger."""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from typing import Any

from sqa.models import AuditEntry
from sqa.storage.db import AuditLogRow, DatabaseStore

GENESIS_HASH = "0" * 64


def _compute_hash(prev_hash: str, payload: dict[str, Any]) -> str:
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(f"{prev_hash}|{canonical}".encode()).hexdigest()


class AuditLogger:
    """Append-only audit trail recording sources, model, reviewer, and final answer text."""

    def __init__(self, db: DatabaseStore) -> None:
        self.db = db

    def append(
        self,
        *,
        event_type: str,
        tenant_id: str,
        questionnaire_id: str,
        question_id: str,
        answer_id: str,
        sources_used: list[str],
        model_id: str,
        guardrail_status: str,
        reviewer: str | None,
        final_text: str,
    ) -> AuditEntry:
        ts = datetime.now(UTC).isoformat()
        with self.db.session_factory() as session:
            last = (
                session.query(AuditLogRow)
                .filter(AuditLogRow.tenant_id == tenant_id)
                .order_by(AuditLogRow.seq.desc())
                .first()
            )
            prev_hash = str(last.entry_hash) if last else GENESIS_HASH
            payload = {
                "event_type": event_type,
                "tenant_id": tenant_id,
                "questionnaire_id": questionnaire_id,
                "question_id": question_id,
                "answer_id": answer_id,
                "sources_used": sources_used,
                "model_id": model_id,
                "guardrail_status": guardrail_status,
                "reviewer": reviewer,
                "final_text": final_text,
                "timestamp": ts,
            }
            entry_hash = _compute_hash(prev_hash, payload)
            row = AuditLogRow(
                event_type=event_type,
                tenant_id=tenant_id,
                questionnaire_id=questionnaire_id,
                question_id=question_id,
                answer_id=answer_id,
                sources_json=json.dumps(sources_used),
                model_id=model_id,
                guardrail_status=guardrail_status,
                reviewer=reviewer,
                final_text=final_text,
                timestamp=ts,
                prev_hash=prev_hash,
                entry_hash=entry_hash,
            )
            session.add(row)
            session.commit()
            session.refresh(row)
            return AuditEntry(
                seq=int(row.seq),
                event_type=event_type,
                tenant_id=tenant_id,
                questionnaire_id=questionnaire_id,
                question_id=question_id,
                answer_id=answer_id,
                sources_used=sources_used,
                model_id=model_id,
                guardrail_status=guardrail_status,
                reviewer=reviewer,
                final_text=final_text,
                timestamp=ts,
                prev_hash=prev_hash,
                entry_hash=entry_hash,
            )

    def list_entries(self, tenant_id: str) -> list[AuditEntry]:
        with self.db.session_factory() as session:
            rows = (
                session.query(AuditLogRow)
                .filter(AuditLogRow.tenant_id == tenant_id)
                .order_by(AuditLogRow.seq.asc())
                .all()
            )
            return [
                AuditEntry(
                    seq=int(r.seq),
                    event_type=str(r.event_type),
                    tenant_id=str(r.tenant_id),
                    questionnaire_id=str(r.questionnaire_id),
                    question_id=str(r.question_id),
                    answer_id=str(r.answer_id),
                    sources_used=json.loads(r.sources_json),
                    model_id=str(r.model_id),
                    guardrail_status=str(r.guardrail_status),
                    reviewer=str(r.reviewer) if r.reviewer is not None else None,
                    final_text=str(r.final_text),
                    timestamp=str(r.timestamp),
                    prev_hash=str(r.prev_hash),
                    entry_hash=str(r.entry_hash),
                )
                for r in rows
            ]

    def verify_chain(self, tenant_id: str) -> dict[str, Any]:
        entries = self.list_entries(tenant_id)
        expected_prev = GENESIS_HASH
        for entry in entries:
            if entry.prev_hash != expected_prev:
                return {"valid": False, "checked": len(entries), "broken_seq": entry.seq}
            payload = {
                "event_type": entry.event_type,
                "tenant_id": entry.tenant_id,
                "questionnaire_id": entry.questionnaire_id,
                "question_id": entry.question_id,
                "answer_id": entry.answer_id,
                "sources_used": entry.sources_used,
                "model_id": entry.model_id,
                "guardrail_status": entry.guardrail_status,
                "reviewer": entry.reviewer,
                "final_text": entry.final_text,
                "timestamp": entry.timestamp,
            }
            computed = _compute_hash(entry.prev_hash, payload)
            if computed != entry.entry_hash:
                return {"valid": False, "checked": len(entries), "broken_seq": entry.seq}
            expected_prev = entry.entry_hash
        return {"valid": True, "checked": len(entries), "broken_seq": None}
