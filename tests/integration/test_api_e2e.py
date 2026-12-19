"""End-to-end FastAPI integration tests covering upload, review write-back, export, and audit."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from sqa.api.app import create_app


def test_api_end_to_end_flow(tmp_path: Path, repo_root: Path) -> None:
    app = create_app(
        database_url=f"sqlite:///{tmp_path / 'api.db'}",
        vector_backend="local",
        llm_mode="mock",
        exports_dir=tmp_path / "exports",
    )
    client = TestClient(app)

    health = client.get("/health")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"

    sample_xlsx = repo_root / "data" / "questionnaires" / "sig_lite_sample.xlsx"
    with sample_xlsx.open("rb") as fh:
        run_resp = client.post(
            "/tenants/tenant-acme/questionnaires/run",
            files={"file": ("sig_lite_sample.xlsx", fh, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
            data={"role": "security_reviewer", "questionnaire_id": "SIG-E2E"},
        )
    assert run_resp.status_code == 200
    body = run_resp.json()
    assert body["total_questions"] == 15
    assert body["pending_review"] >= 4

    queue = client.get("/tenants/tenant-acme/review-queue").json()
    assert queue["count"] >= 4
    first_item = queue["items"][0]

    # Edit and approve an item; confirm it writes back to the answer library and re-indexes.
    rev = client.post(
        f"/tenants/tenant-acme/answers/{first_item['answer_id']}/review",
        json={
            "action": "edit",
            "reviewer": "lead.reviewer@acme.example",
            "edited_answer": "Partial",
            "edited_explanation": "Compensating control approved by CISO pending Q2 remediation.",
            "comment": "Reviewed against exception ticket SEC-104.",
        },
    )
    assert rev.status_code == 200
    assert rev.json()["reindexed_library_id"] is not None

    # Export filled Excel template and Gap Summary.
    xlsx_resp = client.get("/tenants/tenant-acme/questionnaires/SIG-E2E/export/excel")
    assert xlsx_resp.status_code == 200
    assert xlsx_resp.content[:2] == b"PK"

    gaps_resp = client.get("/tenants/tenant-acme/questionnaires/SIG-E2E/export/gaps")
    assert gaps_resp.status_code == 200
    assert gaps_resp.json()["total_gaps"] >= 4

    # Verify tamper-evident audit chain includes draft and review events.
    audit_verify = client.get("/tenants/tenant-acme/audit/verify").json()
    assert audit_verify["valid"] is True
    assert audit_verify["checked"] == 16
