"""Generate synthetic sample vendor security questionnaires (.xlsx, .docx, .pdf)."""

from __future__ import annotations

from pathlib import Path

from docx import Document
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from reportlab.lib.pagesizes import LETTER
from reportlab.pdfgen import canvas

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "data" / "questionnaires"

SIG_LITE_ROWS = [
    ("SIG-01", "Governance", "Does the organization maintain a formal Information Security Management System (ISMS) reviewed annually by executive leadership?"),
    ("SIG-02", "Access Control", "Is phishing-resistant multi-factor authentication (MFA) enforced for all remote administrative access to production environments?"),
    ("SIG-03", "Access Control", "Are user access rights to privileged cloud roles and production databases reviewed at least quarterly?"),
    ("SIG-04", "Access Control", "Are personal unmanaged BYOD laptops permitted to connect directly to production databases?"),
    ("SIG-05", "Cryptography", "Are production databases, object storage buckets, and backups encrypted at rest with AES-256 and KMS rotation?"),
    ("SIG-06", "Cryptography", "Is TLS 1.1 disabled across all external and internal production endpoints?"),
    ("SIG-07", "Cryptography", "Do you support customer-managed BYOK encryption keys on the multi-tenant starter tier?"),
    ("SIG-08", "Resilience", "What are your documented RTO and RPO objectives for Tier-1 production systems?"),
    ("SIG-09", "Resilience", "Are historical financial ledger archives exported annually to encrypted LTO magnetic tape offsite?"),
    ("SIG-10", "Incident Response", "Within what timeframe do you notify enterprise customers of a confirmed severity-1 personal data breach?"),
    ("SIG-11", "Incident Response", "Do you retain hot searchable SIEM logs for 7 full years?"),
    ("SIG-12", "Third-Party Risk", "Do you provide at least 30 days advance notice before onboarding new sub-processors handling customer data?"),
    ("SIG-13", "Emerging Tech", "Do you use autonomous drone patrols around corporate headquarters?"),
    ("SIG-14", "Security Testing", "Do you operate an unrestricted public bug bounty program?"),
    ("SIG-15", "Confidentiality", "Does your company run Project Cobalt air-gapped HSM clusters in Zurich Vault 9?"),
]

CAIQ_ROWS = [
    ("CAIQ-01", "IAM-01", "Are employee SSO, VPN, and cloud console sessions revoked automatically upon termination or offboarding?"),
    ("CAIQ-02", "IAM-02", "Does privileged administrative access use just-in-time (JIT) elevation with session recording?"),
    ("CAIQ-03", "CEK-01", "Are application secrets and API tokens stored in a managed secrets vault with automated 90-day rotation?"),
    ("CAIQ-04", "BCR-01", "Are disaster recovery failover and database restore exercises conducted at least annually?"),
    ("CAIQ-05", "SEF-01", "Are security incident tabletop exercises executed semi-annually?"),
    ("CAIQ-06", "STA-01", "Do critical vendors sign a Data Processing Agreement (DPA) and commit to 30-day data deletion on exit?"),
]

PDF_QUESTIONS = [
    "Q1. Are all employees and contractors required to complete annual information security awareness training?",
    "Q2. Are automated Data Loss Prevention (DLP) controls enforced across both email and encrypted mobile messaging apps?",
    "Q3. Does your company store raw payment card CVV, CVC, or PIN data?",
    "Q4. Are encrypted automated backups protected with immutable WORM retention policies?",
    "Q5. Is security monitoring operated 24x7 via a dedicated or managed Security Operations Center (SOC)?",
    "Q6. Do you maintain post-quantum lattice email signatures for outbound invoices?",
]


def build_excel(path: Path) -> None:
    wb = Workbook()
    ws = wb.active
    ws.title = "SIG_Lite"
    headers = [
        "Question ID",
        "Category",
        "Question",
        "Answer",
        "Explanation",
        "Citations",
        "Confidence",
        "Review Status",
    ]
    ws.append(headers)

    header_fill = PatternFill(start_color="1F4E78", end_color="1F4E78", fill_type="solid")
    header_font = Font(color="FFFFFF", bold=True)
    for col_idx in range(1, len(headers) + 1):
        cell = ws.cell(row=1, column=col_idx)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="left", vertical="center", wrap_text=True)

    for qid, category, question in SIG_LITE_ROWS:
        ws.append([qid, category, question, "", "", "", "", ""])

    widths = [14, 18, 58, 12, 52, 28, 12, 18]
    for idx, width in enumerate(widths, start=1):
        ws.column_dimensions[chr(64 + idx)].width = width

    wb.save(path)


def build_docx(path: Path) -> None:
    doc = Document()
    doc.add_heading("Cloud Security Alliance CAIQ — Sample Synthetic Questionnaire", level=1)
    doc.add_paragraph(
        "Synthetic vendor security assessment fixture generated for local demonstration only."
    )
    table = doc.add_table(rows=1, cols=4)
    table.style = "Table Grid"
    hdr = table.rows[0].cells
    hdr[0].text = "Question ID"
    hdr[1].text = "Control ID"
    hdr[2].text = "Question"
    hdr[3].text = "Vendor Response"
    for qid, control_id, text in CAIQ_ROWS:
        row = table.add_row().cells
        row[0].text = qid
        row[1].text = control_id
        row[2].text = text
        row[3].text = ""
    doc.save(path)


def build_pdf(path: Path) -> None:
    c = canvas.Canvas(str(path), pagesize=LETTER)
    _, height = LETTER
    c.setFont("Helvetica-Bold", 14)
    c.drawString(50, height - 60, "Custom Vendor Security Questionnaire (Synthetic Sample)")
    c.setFont("Helvetica", 10)
    c.drawString(
        50,
        height - 82,
        "Please answer each question with supporting policy citations. Synthetic demo fixture only.",
    )
    y = height - 120
    c.setFont("Helvetica", 10)
    for line in PDF_QUESTIONS:
        c.drawString(50, y, line)
        y -= 34
    c.save()


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    build_excel(OUT_DIR / "sig_lite_sample.xlsx")
    build_docx(OUT_DIR / "caiq_sample.docx")
    build_pdf(OUT_DIR / "custom_vendor_form.pdf")
    print(f"Generated synthetic questionnaires in {OUT_DIR}")


if __name__ == "__main__":
    main()
