"""Parse Excel, Word, and PDF questionnaires and classify by ISO 27001, SOC 2, and MAS TRM."""

from __future__ import annotations

import re
from pathlib import Path

from docx import Document
from openpyxl import load_workbook
from pypdf import PdfReader

from sqa.models import DomainTags, Question

QUESTION_LINE_RE = re.compile(r"^\s*(?:Q?\d+[\.\):]|[-•])\s+(.+)", re.IGNORECASE)

DOMAIN_RULES: list[tuple[tuple[str, ...], list[str], list[str], list[str]]] = [
    (
        ("mfa", "multi-factor", "authentication", "rbac", "least privilege", "access review", "offboarding", "jit", "byod", "privileged"),
        ["A.5.15", "A.5.18", "A.8.5"],
        ["CC6.1", "CC6.2", "CC6.3"],
        ["9.1", "9.2", "9.4"],
    ),
    (
        ("encrypt", "aes", "kms", "tls", "secret", "key", "byok", "cvv", "card", "cipher"),
        ["A.8.24", "A.5.33"],
        ["CC6.1", "CC6.7"],
        ["11.1", "11.2"],
    ),
    (
        ("rto", "rpo", "backup", "disaster recovery", "failover", "worm", "availability", "tape", "cold-site", "resilience"),
        ["A.5.30", "A.8.13", "A.8.14"],
        ["A1.2", "A1.3"],
        ["8.1", "8.2", "8.3"],
    ),
    (
        ("incident", "breach", "siem", "log", "soc", "forensic", "tabletop", "notification"),
        ["A.5.24", "A.5.26", "A.8.15"],
        ["CC7.2", "CC7.3", "CC7.4"],
        ["10.1", "10.2", "12.1"],
    ),
    (
        ("vendor", "sub-processor", "subprocessor", "third-party", "dpa", "fourth-party", "outsourc", "exit"),
        ["A.5.19", "A.5.20", "A.5.21"],
        ["CC9.2"],
        ["5.1", "5.2"],
    ),
    (
        ("isms", "policy", "training", "awareness", "penetration", "pentest", "bug bounty", "dlp", "physical", "data center", "governance"),
        ["A.5.1", "A.6.3", "A.8.8", "A.7.1"],
        ["CC1.4", "CC2.2", "CC7.1"],
        ["3.1", "4.1", "13.1"],
    ),
]


def classify_question(text: str) -> DomainTags:
    low = text.lower()
    iso: list[str] = []
    soc2: list[str] = []
    mas: list[str] = []
    for keywords, iso_codes, soc2_codes, mas_codes in DOMAIN_RULES:
        if any(kw in low for kw in keywords):
            for c in iso_codes:
                if c not in iso:
                    iso.append(c)
            for c in soc2_codes:
                if c not in soc2:
                    soc2.append(c)
            for c in mas_codes:
                if c not in mas:
                    mas.append(c)
    if not iso and not soc2 and not mas:
        iso.append("A.5.1")
        soc2.append("CC1.1")
        mas.append("3.1")
    return DomainTags(iso27001=iso, soc2=soc2, mas_trm=mas)


def _find_col(headers: list[str], candidates: tuple[str, ...]) -> int | None:
    lowered = [h.strip().lower() for h in headers]
    for cand in candidates:
        for idx, h in enumerate(lowered):
            if cand == h or cand in h:
                return idx
    return None


def parse_excel(path: Path, questionnaire_id: str | None = None) -> list[Question]:
    qid_prefix = questionnaire_id or path.stem
    wb = load_workbook(path, data_only=True)
    questions: list[Question] = []
    for sheet_name in wb.sheetnames:
        ws = wb[sheet_name]
        rows = list(ws.iter_rows(values_only=True))
        if not rows:
            continue
        headers = [str(c) if c is not None else "" for c in rows[0]]
        q_col = _find_col(headers, ("question", "prompt", "requirement", "control description"))
        if q_col is None:
            continue
        id_col = _find_col(headers, ("question id", "id", "ref", "control id"))
        cat_col = _find_col(headers, ("category", "domain", "section"))
        for row_idx, row in enumerate(rows[1:], start=2):
            if q_col >= len(row) or not row[q_col]:
                continue
            text = str(row[q_col]).strip()
            if not text:
                continue
            q_id = (
                str(row[id_col]).strip()
                if id_col is not None and id_col < len(row) and row[id_col]
                else f"{sheet_name}-{row_idx}"
            )
            category = (
                str(row[cat_col]).strip()
                if cat_col is not None and cat_col < len(row) and row[cat_col]
                else ""
            )
            questions.append(
                Question(
                    question_id=q_id,
                    questionnaire_id=qid_prefix,
                    source_format="xlsx",
                    location=f"{sheet_name}!R{row_idx}",
                    category=category,
                    original_text=text,
                    domains=classify_question(text),
                )
            )
    return questions


def parse_docx(path: Path, questionnaire_id: str | None = None) -> list[Question]:
    qid_prefix = questionnaire_id or path.stem
    doc = Document(str(path))
    questions: list[Question] = []
    for t_idx, table in enumerate(doc.tables, start=1):
        if not table.rows:
            continue
        headers = [cell.text.strip() for cell in table.rows[0].cells]
        q_col = _find_col(headers, ("question", "requirement", "control"))
        if q_col is None:
            continue
        id_col = _find_col(headers, ("question id", "id", "ref"))
        cat_col = _find_col(headers, ("control id", "domain", "category"))
        for r_idx, row in enumerate(table.rows[1:], start=2):
            text = row.cells[q_col].text.strip()
            if not text:
                continue
            q_id = (
                row.cells[id_col].text.strip()
                if id_col is not None and row.cells[id_col].text.strip()
                else f"T{t_idx}-R{r_idx}"
            )
            category = row.cells[cat_col].text.strip() if cat_col is not None else ""
            questions.append(
                Question(
                    question_id=q_id,
                    questionnaire_id=qid_prefix,
                    source_format="docx",
                    location=f"Table{t_idx}!R{r_idx}",
                    category=category,
                    original_text=text,
                    domains=classify_question(text),
                )
            )
    if not questions:
        for p_idx, para in enumerate(doc.paragraphs, start=1):
            text = para.text.strip()
            if text.endswith("?") or QUESTION_LINE_RE.match(text):
                clean = QUESTION_LINE_RE.sub(r"\1", text).strip()
                questions.append(
                    Question(
                        question_id=f"DOCX-{len(questions) + 1:02d}",
                        questionnaire_id=qid_prefix,
                        source_format="docx",
                        location=f"Para{p_idx}",
                        original_text=clean,
                        domains=classify_question(clean),
                    )
                )
    return questions


def parse_pdf(path: Path, questionnaire_id: str | None = None) -> list[Question]:
    qid_prefix = questionnaire_id or path.stem
    reader = PdfReader(str(path))
    questions: list[Question] = []
    for p_idx, page in enumerate(reader.pages, start=1):
        extracted = page.extract_text() or ""
        for l_idx, raw_line in enumerate(extracted.splitlines(), start=1):
            line = raw_line.strip()
            if not line:
                continue
            match = QUESTION_LINE_RE.match(line)
            if match or (line.endswith("?") and len(line) > 20):
                clean = match.group(1).strip() if match else line
                questions.append(
                    Question(
                        question_id=f"PDF-{len(questions) + 1:02d}",
                        questionnaire_id=qid_prefix,
                        source_format="pdf",
                        location=f"Page{p_idx}:L{l_idx}",
                        original_text=clean,
                        domains=classify_question(clean),
                    )
                )
    return questions


def parse_questionnaire(path: Path, questionnaire_id: str | None = None) -> list[Question]:
    suffix = path.suffix.lower()
    if suffix == ".xlsx":
        return parse_excel(path, questionnaire_id=questionnaire_id)
    if suffix == ".docx":
        return parse_docx(path, questionnaire_id=questionnaire_id)
    if suffix == ".pdf":
        return parse_pdf(path, questionnaire_id=questionnaire_id)
    raise ValueError(f"Unsupported questionnaire format: {suffix}")
