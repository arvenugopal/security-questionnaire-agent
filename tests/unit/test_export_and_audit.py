"""Unit tests for Excel template export, gap summary generation, and SHA-256 audit log chain."""

from __future__ import annotations

from pathlib import Path

from openpyxl import load_workbook

from sqa.agents.workflow import QuestionnaireAgent
from sqa.config import AppConfig
from sqa.export.exporter import build_gap_summary, fill_excel_template, render_gap_markdown
from sqa.llm.gateway import ModelGateway
from sqa.parsers.questionnaire import parse_questionnaire
from sqa.rag.store import LocalVectorStore
from sqa.storage.audit import AuditLogger
from sqa.storage.db import AuditLogRow, DatabaseStore


def test_excel_export_and_gap_summary(
    tmp_path: Path, repo_root: Path, app_config: AppConfig, seeded_store: LocalVectorStore
) -> None:
    template = repo_root / "data" / "questionnaires" / "sig_lite_sample.xlsx"
    questions = parse_questionnaire(template, questionnaire_id="SIG-DEMO")
    agent = QuestionnaireAgent(
        config=app_config,
        store=seeded_store,
        gateway=ModelGateway(mode="mock"),
    )
    answers = agent.run_questionnaire(questions)
    out_xlsx = tmp_path / "sig_lite_filled.xlsx"
    fill_excel_template(template, answers, out_xlsx)

    wb = load_workbook(out_xlsx)
    assert "SIG_Lite" in wb.sheetnames
    assert "Gap_Summary" in wb.sheetnames
    ws = wb["SIG_Lite"]
    # Answer column (col 4) should be populated for every question row.
    assert ws.cell(row=2, column=4).value in ("Yes", "No", "Partial", "Abstain")
    assert ws.cell(row=2, column=6).value is not None

    gaps = build_gap_summary(answers)
    assert len(gaps) >= 4
    md = render_gap_markdown(gaps, "SIG-DEMO")
    assert "Security Gap Summary — SIG-DEMO" in md


def test_audit_log_hash_chain_and_tamper_detection(tmp_path: Path) -> None:
    db = DatabaseStore(f"sqlite:///{tmp_path / 'audit.db'}")
    audit = AuditLogger(db)
    audit.append(
        event_type="answer_drafted",
        tenant_id="tenant-acme",
        questionnaire_id="Q1",
        question_id="SIG-01",
        answer_id="A1",
        sources_used=["POL-INFOSEC:1.1@2.4"],
        model_id="mock-deterministic-v1",
        guardrail_status="passed",
        reviewer=None,
        final_text="[Yes] ISMS maintained.",
    )
    audit.append(
        event_type="answer_reviewed",
        tenant_id="tenant-acme",
        questionnaire_id="Q1",
        question_id="SIG-01",
        answer_id="A1",
        sources_used=["POL-INFOSEC:1.1@2.4"],
        model_id="mock-deterministic-v1",
        guardrail_status="passed",
        reviewer="alice.reviewer",
        final_text="[Yes] Verified by CISO office.",
    )
    assert audit.verify_chain("tenant-acme") == {"valid": True, "checked": 2, "broken_seq": None}

    # Tamper directly with row 1 and confirm verification catches it.
    with db.session_factory() as session:
        row = session.query(AuditLogRow).filter(AuditLogRow.seq == 1).first()
        row.final_text = "[No] Tampered text"
        session.commit()

    check = audit.verify_chain("tenant-acme")
    assert check["valid"] is False
    assert check["broken_seq"] == 1
