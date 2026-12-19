"""FastAPI backend for Security Questionnaire Agent."""

from __future__ import annotations

import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse

from sqa.agents.workflow import QuestionnaireAgent
from sqa.config import load_app_config, load_env_settings
from sqa.export.exporter import build_gap_summary, fill_excel_template, render_gap_markdown
from sqa.llm.gateway import ModelGateway
from sqa.models import Chunk, ReviewRequest
from sqa.parsers.questionnaire import parse_questionnaire
from sqa.rag.embeddings import BedrockTitanEmbedder, Embedder, LocalHashEmbedder
from sqa.rag.ingest import load_answer_library, load_policy_directory
from sqa.rag.store import LocalVectorStore, PgVectorStore, VectorStore
from sqa.storage.audit import AuditLogger
from sqa.storage.db import DatabaseStore

SAFE_NAME_RE = re.compile(r"[^A-Za-z0-9._-]+")


def _safe_filename(name: str) -> str:
    base = Path(name).name
    cleaned = SAFE_NAME_RE.sub("_", base).strip("._")
    return cleaned or "questionnaire.xlsx"


def create_app(
    *,
    database_url: str | None = None,
    vector_backend: str | None = None,
    llm_mode: str | None = None,
    exports_dir: Path | None = None,
) -> FastAPI:
    cfg = load_app_config()
    env = load_env_settings()
    root = cfg.repo_root

    db_url = database_url or env.database_url
    backend = vector_backend or env.vector_backend
    mode = llm_mode or env.llm_mode or cfg.llm.default_mode
    exp_dir = Path(exports_dir or env.exports_dir)
    upload_dir = exp_dir / "uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)

    region = env.bedrock_region or cfg.llm.bedrock_region
    embedder: Embedder = (
        BedrockTitanEmbedder(region=region, dim=cfg.rag.embedding_dim)
        if mode == "bedrock" and backend == "pgvector"
        else LocalHashEmbedder(dim=cfg.rag.embedding_dim)
    )
    store: VectorStore = (
        PgVectorStore(db_url, embedder=embedder, dim=cfg.rag.embedding_dim)
        if backend == "pgvector"
        else LocalVectorStore(embedder=embedder)
    )
    db = DatabaseStore(db_url)
    audit = AuditLogger(db)
    gateway = ModelGateway(
        mode=mode,
        bedrock_region=region,
        bedrock_model_id=env.bedrock_model_id or cfg.llm.bedrock_model_id,
        bedrock_guardrail_id=env.bedrock_guardrail_id or cfg.llm.bedrock_guardrail_id,
        bedrock_guardrail_version=env.bedrock_guardrail_version or cfg.llm.bedrock_guardrail_version,
    )
    agent = QuestionnaireAgent(config=cfg, store=store, gateway=gateway, db=db, audit=audit)

    def _seed_defaults() -> int:
        chunks = load_policy_directory(root / "data" / "policies", embedder)
        chunks.extend(
            load_answer_library(root / "data" / "answer_library" / "approved_answers.json", embedder)
        )
        return store.upsert(chunks)

    if store.count() == 0:
        _seed_defaults()

    app = FastAPI(
        title="Security Questionnaire Agent API",
        version="0.1.0",
        description="Reference build using synthetic security policies and questionnaires.",
    )
    app.state.store = store
    app.state.db = db
    app.state.audit = audit
    app.state.agent = agent
    app.state.upload_map = {}

    @app.get("/health")
    def health() -> dict[str, Any]:
        return {
            "status": "ok",
            "llm_mode": mode,
            "vector_backend": backend,
            "indexed_chunks": store.count(),
        }

    @app.post("/tenants/{tenant_id}/ingest")
    def ingest_tenant(tenant_id: str) -> dict[str, Any]:
        all_chunks = load_policy_directory(root / "data" / "policies", embedder)
        all_chunks.extend(
            load_answer_library(root / "data" / "answer_library" / "approved_answers.json", embedder)
        )
        tenant_chunks = [c for c in all_chunks if c.tenant_id == tenant_id]
        count = store.upsert(tenant_chunks)
        return {"tenant_id": tenant_id, "ingested_chunks": count}

    @app.post("/tenants/{tenant_id}/questionnaires/run")
    async def run_questionnaire_upload(
        tenant_id: str,
        file: UploadFile = File(...),
        role: str = Form("security_reviewer"),
        questionnaire_id: str = Form(""),
    ) -> dict[str, Any]:
        safe_name = _safe_filename(file.filename or "questionnaire.xlsx")
        suffix = Path(safe_name).suffix.lower()
        if suffix not in (".xlsx", ".docx", ".pdf"):
            raise HTTPException(status_code=400, detail=f"Unsupported file format: {suffix}")

        q_id = questionnaire_id.strip() or f"{Path(safe_name).stem}-{datetime.now(UTC).strftime('%Y%m%d%H%M%S')}"
        q_id = SAFE_NAME_RE.sub("-", q_id)
        saved_path = upload_dir / f"{tenant_id}_{q_id}{suffix}"
        content = await file.read()
        saved_path.write_bytes(content)
        app.state.upload_map[(tenant_id, q_id)] = saved_path

        questions = parse_questionnaire(saved_path, questionnaire_id=q_id)
        if not questions:
            raise HTTPException(status_code=422, detail="No questions could be parsed from the uploaded file.")
        answers = agent.run_questionnaire(questions, tenant_id=tenant_id, role=role)
        review_count = sum(1 for a in answers if a.needs_review)
        return {
            "tenant_id": tenant_id,
            "questionnaire_id": q_id,
            "total_questions": len(answers),
            "auto_drafted": len(answers) - review_count,
            "pending_review": review_count,
            "answers": [a.model_dump(mode="json") for a in answers],
        }

    @app.get("/tenants/{tenant_id}/questionnaires/{questionnaire_id}/answers")
    def get_answers(tenant_id: str, questionnaire_id: str) -> dict[str, Any]:
        answers = db.list_answers(tenant_id=tenant_id, questionnaire_id=questionnaire_id)
        return {
            "tenant_id": tenant_id,
            "questionnaire_id": questionnaire_id,
            "count": len(answers),
            "answers": [a.model_dump(mode="json") for a in answers],
        }

    @app.get("/tenants/{tenant_id}/review-queue")
    def get_review_queue(tenant_id: str, reason: str | None = None) -> dict[str, Any]:
        items = db.list_review_queue(tenant_id=tenant_id, reason=reason)
        return {
            "tenant_id": tenant_id,
            "count": len(items),
            "items": [i.model_dump(mode="json") for i in items],
        }

    @app.post("/tenants/{tenant_id}/answers/{answer_id}/review")
    def review_answer(tenant_id: str, answer_id: str, req: ReviewRequest) -> dict[str, Any]:
        draft = db.get_answer(tenant_id=tenant_id, answer_id=answer_id)
        if draft is None:
            raise HTTPException(status_code=404, detail="Answer not found")

        now = datetime.now(UTC)
        new_answer = req.edited_answer if (req.action == "edit" and req.edited_answer) else draft.answer
        new_text = req.edited_explanation if (req.action == "edit" and req.edited_explanation) else (draft.final_text or draft.explanation)
        new_status = {"approve": "approved", "edit": "edited", "reject": "rejected"}[req.action]

        updated = draft.model_copy(
            update={
                "answer": new_answer,
                "final_text": new_text,
                "status": new_status,
                "needs_review": False,
                "reviewer": req.reviewer,
                "review_comment": req.comment,
                "updated_at": now,
            }
        )
        db.save_answer(updated)

        reindexed_library_id: str | None = None
        if req.action in ("approve", "edit"):
            reindexed_library_id = db.save_approved_library_item(updated, reviewer=req.reviewer)
            lib_content = f"Q: {updated.question_text} A: {new_text} Status: {new_answer}."
            chunk = Chunk(
                chunk_id=f"{tenant_id}:LIB:{reindexed_library_id}",
                tenant_id=tenant_id,
                doc_id=updated.citations[0].doc_id if updated.citations else "ANSWER-LIB",
                title="Approved Answer Library",
                doc_type="answer_library",
                section=updated.citations[0].section if updated.citations else updated.question_id,
                heading=updated.question_text[:80],
                owner=req.reviewer,
                version=updated.citations[0].version if updated.citations else "1.0",
                review_date=now.date(),
                allowed_roles=["security_reviewer", "compliance_lead", "policy_admin"],
                declared_status=new_answer if new_answer in ("Yes", "No", "Partial") else None,
                content=lib_content,
                embedding=embedder.embed(lib_content),
            )
            store.upsert([chunk])

        audit.append(
            event_type=f"answer_{new_status}",
            tenant_id=tenant_id,
            questionnaire_id=updated.questionnaire_id,
            question_id=updated.question_id,
            answer_id=updated.answer_id,
            sources_used=[f"{c.doc_id}:{c.section}@{c.version}" for c in updated.citations],
            model_id=updated.model_id,
            guardrail_status=updated.guardrail_status,
            reviewer=req.reviewer,
            final_text=f"[{updated.answer}] {new_text}",
        )
        return {
            "answer": updated.model_dump(mode="json"),
            "reindexed_library_id": reindexed_library_id,
        }

    @app.get("/tenants/{tenant_id}/questionnaires/{questionnaire_id}/export/excel")
    def export_excel(tenant_id: str, questionnaire_id: str) -> FileResponse:
        answers = db.list_answers(tenant_id=tenant_id, questionnaire_id=questionnaire_id)
        if not answers:
            raise HTTPException(status_code=404, detail="Questionnaire answers not found")
        orig = app.state.upload_map.get((tenant_id, questionnaire_id))
        if orig is None or orig.suffix.lower() != ".xlsx":
            orig = root / "data" / "questionnaires" / "sig_lite_sample.xlsx"
        out_path = exp_dir / f"{tenant_id}_{questionnaire_id}_filled.xlsx"
        fill_excel_template(orig, answers, out_path)
        return FileResponse(
            path=out_path,
            filename=out_path.name,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )

    @app.get("/tenants/{tenant_id}/questionnaires/{questionnaire_id}/export/gaps")
    def export_gaps(tenant_id: str, questionnaire_id: str) -> dict[str, Any]:
        answers = db.list_answers(tenant_id=tenant_id, questionnaire_id=questionnaire_id)
        if not answers:
            raise HTTPException(status_code=404, detail="Questionnaire answers not found")
        gaps = build_gap_summary(answers)
        return {
            "tenant_id": tenant_id,
            "questionnaire_id": questionnaire_id,
            "total_gaps": len(gaps),
            "gaps": [g.model_dump(mode="json") for g in gaps],
            "markdown": render_gap_markdown(gaps, questionnaire_id),
        }

    @app.get("/tenants/{tenant_id}/audit")
    def get_audit(tenant_id: str) -> dict[str, Any]:
        entries = audit.list_entries(tenant_id)
        return {"tenant_id": tenant_id, "count": len(entries), "entries": [e.model_dump(mode="json") for e in entries]}

    @app.get("/tenants/{tenant_id}/audit/verify")
    def verify_audit(tenant_id: str) -> dict[str, Any]:
        return audit.verify_chain(tenant_id)

    return app


app = create_app()
