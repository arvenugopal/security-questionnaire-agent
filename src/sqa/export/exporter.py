"""Fill original Excel templates in place and produce gap summary reports."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from openpyxl import load_workbook
from openpyxl.styles import Alignment, Font, PatternFill

from sqa.models import DraftAnswer, GapItem


def _priority_for(draft: DraftAnswer) -> Literal["high", "medium", "low"]:
    if draft.answer == "No" or "conflicting_sources" in draft.review_reasons or "no_source" in draft.review_reasons:
        return "high"
    if draft.answer in ("Partial", "Abstain") or "stale_policy" in draft.review_reasons:
        return "medium"
    return "low"


def _recommendation_for(draft: DraftAnswer) -> str:
    if "conflicting_sources" in draft.review_reasons:
        return "Reconcile conflicting policy versions and archive superseded legacy notes."
    if "stale_policy" in draft.review_reasons:
        return "Complete overdue policy review and update review_date within governance cycle."
    if "no_source" in draft.review_reasons:
        return "Author an approved policy statement or formally record exception/not-applicable status."
    if "guardrail_flagged" in draft.review_reasons:
        return "Verify guardrail finding, redact sensitive values, and confirm reviewer sign-off."
    if draft.answer == "No":
        return "Evaluate compensating control or add control remediation item to security roadmap."
    if draft.answer == "Partial":
        return "Expand control scope to close documented coverage exception."
    return "Maintain existing control evidence."


def build_gap_summary(answers: list[DraftAnswer]) -> list[GapItem]:
    gaps: list[GapItem] = []
    for d in answers:
        is_gap = d.answer in ("No", "Partial", "Abstain") or any(
            r in d.review_reasons
            for r in ("no_source", "conflicting_sources", "stale_policy", "guardrail_flagged")
        )
        if not is_gap:
            continue
        owner = d.citations[0].owner if d.citations else "CISO Office (Unassigned)"
        cited_doc = f"{d.citations[0].doc_id} §{d.citations[0].section}" if d.citations else "None"
        gaps.append(
            GapItem(
                question_id=d.question_id,
                question_text=d.question_text,
                answer=d.answer,
                reasons=list(d.review_reasons),
                priority=_priority_for(d),
                owner=owner,
                cited_doc=cited_doc,
                recommendation=_recommendation_for(d),
            )
        )
    order = {"high": 0, "medium": 1, "low": 2}
    gaps.sort(key=lambda g: (order[g.priority], g.question_id))
    return gaps


def render_gap_markdown(gaps: list[GapItem], questionnaire_id: str) -> str:
    lines = [
        f"# Security Gap Summary — {questionnaire_id}",
        "",
        f"Total flagged gaps / follow-ups: **{len(gaps)}**",
        "",
        "| Priority | Question ID | Answer | Reasons | Owner | Source | Recommended Action |",
        "| :--- | :--- | :--- | :--- | :--- | :--- | :--- |",
    ]
    for g in gaps:
        reasons = ", ".join(g.reasons) if g.reasons else "control_gap"
        lines.append(
            f"| {g.priority.upper()} | {g.question_id} | {g.answer} | {reasons} | {g.owner} | {g.cited_doc} | {g.recommendation} |"
        )
    return "\n".join(lines) + "\n"


def _ensure_col(ws, headers: list[str], name: str) -> int:
    low = [h.strip().lower() for h in headers]
    if name.lower() in low:
        return low.index(name.lower()) + 1
    idx = len(headers) + 1
    headers.append(name)
    cell = ws.cell(row=1, column=idx, value=name)
    cell.fill = PatternFill(start_color="1F4E78", end_color="1F4E78", fill_type="solid")
    cell.font = Font(color="FFFFFF", bold=True)
    return idx


def fill_excel_template(
    template_path: Path,
    answers: list[DraftAnswer],
    output_path: Path,
) -> Path:
    """Populate the original Excel workbook preserving sheets/rows and adding Gap_Summary."""
    wb = load_workbook(template_path)
    by_qid = {a.question_id: a for a in answers}

    for sheet_name in wb.sheetnames:
        ws = wb[sheet_name]
        header_row = [str(ws.cell(row=1, column=c).value or "") for c in range(1, ws.max_column + 1)]
        id_idx = None
        for i, h in enumerate(header_row, start=1):
            if h.strip().lower() in ("question id", "id", "ref"):
                id_idx = i
                break
        if id_idx is None:
            continue

        ans_col = _ensure_col(ws, header_row, "Answer")
        exp_col = _ensure_col(ws, header_row, "Explanation")
        cit_col = _ensure_col(ws, header_row, "Citations")
        conf_col = _ensure_col(ws, header_row, "Confidence")
        stat_col = _ensure_col(ws, header_row, "Review Status")

        for row_idx in range(2, ws.max_row + 1):
            qid = str(ws.cell(row=row_idx, column=id_idx).value or "").strip()
            draft = by_qid.get(qid)
            if not draft:
                continue
            cite_str = "; ".join(f"{c.doc_id} §{c.section} (v{c.version})" for c in draft.citations)
            status_str = draft.status + (f" [{', '.join(draft.review_reasons)}]" if draft.review_reasons else "")
            ws.cell(row=row_idx, column=ans_col, value=draft.answer)
            exp_cell = ws.cell(row=row_idx, column=exp_col, value=draft.final_text or draft.explanation)
            exp_cell.alignment = Alignment(wrap_text=True, vertical="top")
            ws.cell(row=row_idx, column=cit_col, value=cite_str or "None")
            ws.cell(row=row_idx, column=conf_col, value=draft.confidence)
            ws.cell(row=row_idx, column=stat_col, value=status_str)

    if "Gap_Summary" in wb.sheetnames:
        del wb["Gap_Summary"]
    gap_ws = wb.create_sheet("Gap_Summary")
    gap_headers = ["Priority", "Question ID", "Answer", "Reasons", "Owner", "Source", "Recommendation"]
    gap_ws.append(gap_headers)
    for col_idx in range(1, len(gap_headers) + 1):
        cell = gap_ws.cell(row=1, column=col_idx)
        cell.fill = PatternFill(start_color="7F1D1D", end_color="7F1D1D", fill_type="solid")
        cell.font = Font(color="FFFFFF", bold=True)

    for g in build_gap_summary(answers):
        gap_ws.append([g.priority.upper(), g.question_id, g.answer, ", ".join(g.reasons), g.owner, g.cited_doc, g.recommendation])

    output_path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(output_path)
    return output_path
