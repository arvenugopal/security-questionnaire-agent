"""Unit tests for Excel, Word, and PDF questionnaire parsers and domain classifier."""

from __future__ import annotations

from pathlib import Path

from sqa.parsers.questionnaire import classify_question, parse_questionnaire


def test_classify_question_maps_iso_soc2_and_mas_trm() -> None:
    enc = classify_question("Are backups encrypted at rest with AES-256 and KMS keys?")
    assert "A.8.24" in enc.iso27001
    assert "CC6.1" in enc.soc2
    assert "11.1" in enc.mas_trm

    iam = classify_question("Is phishing-resistant MFA enforced for privileged RBAC access?")
    assert "A.8.5" in iam.iso27001
    assert "CC6.1" in iam.soc2
    assert "9.1" in iam.mas_trm


def test_parse_excel_word_and_pdf_samples(repo_root: Path) -> None:
    q_dir = repo_root / "data" / "questionnaires"
    xlsx_qs = parse_questionnaire(q_dir / "sig_lite_sample.xlsx")
    docx_qs = parse_questionnaire(q_dir / "caiq_sample.docx")
    pdf_qs = parse_questionnaire(q_dir / "custom_vendor_form.pdf")

    assert len(xlsx_qs) == 15
    assert xlsx_qs[0].question_id == "SIG-01"
    assert xlsx_qs[0].location == "SIG_Lite!R2"
    assert xlsx_qs[0].source_format == "xlsx"

    assert len(docx_qs) == 6
    assert docx_qs[0].question_id == "CAIQ-01"
    assert docx_qs[0].source_format == "docx"

    assert len(pdf_qs) == 6
    assert pdf_qs[0].source_format == "pdf"
    assert "awareness training" in pdf_qs[0].original_text.lower()
