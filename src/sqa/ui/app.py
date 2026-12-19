"""Streamlit Reviewer UI for Security Questionnaire Agent (synthetic reference build)."""

from __future__ import annotations

import os
from typing import Any

import httpx
import streamlit as st

API_URL = os.getenv("SQA_API_URL", "http://localhost:8000").rstrip("/")

st.set_page_config(page_title="Security Questionnaire Agent", layout="wide")
st.title("Security Questionnaire Agent — Reviewer Workbench")
st.caption("Reference build with synthetic policies and sample questionnaires. Not a production system.")

with st.sidebar:
    tenant_id = st.selectbox("Tenant", ["tenant-acme", "tenant-other"], index=0)
    role = st.selectbox("Role", ["security_reviewer", "compliance_lead", "policy_admin"], index=0)
    reviewer = st.text_input("Reviewer Identity", value="sec.reviewer@acme.example")
    if st.button("Re-index Policies"):
        r = httpx.post(f"{API_URL}/tenants/{tenant_id}/ingest", timeout=30.0)
        st.success(f"Ingested: {r.json()}")
    try:
        health = httpx.get(f"{API_URL}/health", timeout=5.0).json()
        st.json(health)
    except Exception as exc:  # pragma: no cover - UI connectivity feedback
        st.error(f"API unreachable at {API_URL}: {exc}")

tab_upload, tab_review, tab_export, tab_audit = st.tabs(
    ["1. Upload & Run", "2. Reviewer Queue", "3. Export & Gaps", "4. Audit Trail"]
)

with tab_upload:
    st.subheader("Run a Vendor Security Questionnaire (.xlsx, .docx, .pdf)")
    uploaded = st.file_uploader("Upload questionnaire", type=["xlsx", "docx", "pdf"])
    q_id_input = st.text_input("Questionnaire ID (optional)", value="")
    if uploaded is not None and st.button("Process Questionnaire"):
        files = {"file": (uploaded.name, uploaded.getvalue())}
        data = {"role": role, "questionnaire_id": q_id_input}
        resp = httpx.post(
            f"{API_URL}/tenants/{tenant_id}/questionnaires/run",
            files=files,
            data=data,
            timeout=60.0,
        )
        if resp.status_code == 200:
            payload: dict[str, Any] = resp.json()
            st.session_state["last_qid"] = payload["questionnaire_id"]
            st.success(
                f"Processed {payload['total_questions']} questions "
                f"({payload['auto_drafted']} auto-drafted, {payload['pending_review']} sent to review)."
            )
            st.dataframe(
                [
                    {
                        "ID": a["question_id"],
                        "Answer": a["answer"],
                        "Confidence": a["confidence"],
                        "Reasons": ", ".join(a["review_reasons"]),
                        "Status": a["status"],
                        "Question": a["question_text"][:90],
                    }
                    for a in payload["answers"]
                ],
                use_container_width=True,
            )
        else:
            st.error(f"Failed ({resp.status_code}): {resp.text}")

with tab_review:
    st.subheader("Low-Confidence & Flagged Answers Queue")
    reason_filter = st.selectbox(
        "Filter by reason",
        ["All", "no_source", "conflicting_sources", "stale_policy", "guardrail_flagged", "low_confidence"],
    )
    params = {} if reason_filter == "All" else {"reason": reason_filter}
    q_resp = httpx.get(f"{API_URL}/tenants/{tenant_id}/review-queue", params=params, timeout=15.0)
    items = q_resp.json().get("items", []) if q_resp.status_code == 200 else []
    st.write(f"**{len(items)}** items awaiting review.")
    for item in items:
        with st.expander(
            f"[{item['question_id']}] {item['answer']} | conf={item['confidence']} | reasons={item['review_reasons']}"
        ):
            st.markdown(f"**Question:** {item['question_text']}")
            st.markdown(
                f"**Domains:** ISO `{', '.join(item['domains']['iso27001'])}` | "
                f"SOC2 `{', '.join(item['domains']['soc2'])}` | "
                f"MAS TRM `{', '.join(item['domains']['mas_trm'])}`"
            )
            st.markdown(f"**Draft Explanation:** {item['explanation']}")
            if item["citations"]:
                st.markdown("**Cited Sources:**")
                for c in item["citations"]:
                    st.caption(
                        f"{c['doc_id']} §{c['section']} (v{c['version']}, owner: {c['owner']}, reviewed: {c['review_date']}, sim={c['similarity']}): {c['excerpt']}"
                    )
            edited_ans = st.selectbox(
                "Final Answer",
                ["Yes", "No", "Partial", "Abstain"],
                index=["Yes", "No", "Partial", "Abstain"].index(item["answer"]),
                key=f"ans_{item['answer_id']}",
            )
            edited_exp = st.text_area(
                "Final Explanation",
                value=item.get("final_text") or item["explanation"],
                key=f"exp_{item['answer_id']}",
            )
            comment = st.text_input("Reviewer Comment", key=f"cmt_{item['answer_id']}")
            col1, col2, col3 = st.columns(3)
            if col1.button("Approve", key=f"app_{item['answer_id']}"):
                r = httpx.post(
                    f"{API_URL}/tenants/{tenant_id}/answers/{item['answer_id']}/review",
                    json={"action": "approve", "reviewer": reviewer, "comment": comment},
                    timeout=15.0,
                )
                st.success(f"Approved & indexed to library: {r.json().get('reindexed_library_id')}")
            if col2.button("Edit & Approve", key=f"edt_{item['answer_id']}"):
                r = httpx.post(
                    f"{API_URL}/tenants/{tenant_id}/answers/{item['answer_id']}/review",
                    json={
                        "action": "edit",
                        "reviewer": reviewer,
                        "edited_answer": edited_ans,
                        "edited_explanation": edited_exp,
                        "comment": comment,
                    },
                    timeout=15.0,
                )
                st.success(f"Edited & indexed to library: {r.json().get('reindexed_library_id')}")
            if col3.button("Reject", key=f"rej_{item['answer_id']}"):
                httpx.post(
                    f"{API_URL}/tenants/{tenant_id}/answers/{item['answer_id']}/review",
                    json={"action": "reject", "reviewer": reviewer, "comment": comment},
                    timeout=15.0,
                )
                st.warning("Rejected and recorded in audit trail.")

with tab_export:
    st.subheader("Export Filled Excel Template & Gap Summary")
    export_qid = st.text_input("Questionnaire ID", value=st.session_state.get("last_qid", ""))
    if export_qid:
        if st.button("Load Gap Summary"):
            gr = httpx.get(
                f"{API_URL}/tenants/{tenant_id}/questionnaires/{export_qid}/export/gaps",
                timeout=15.0,
            )
            if gr.status_code == 200:
                st.markdown(gr.json()["markdown"])
            else:
                st.error(gr.text)
        st.markdown(
            f"[Download Filled Excel]({API_URL}/tenants/{tenant_id}/questionnaires/{export_qid}/export/excel)"
        )

with tab_audit:
    st.subheader("Tamper-Evident SHA-256 Audit Log")
    if st.button("Verify Hash Chain"):
        vr = httpx.get(f"{API_URL}/tenants/{tenant_id}/audit/verify", timeout=15.0)
        st.json(vr.json())
    ar = httpx.get(f"{API_URL}/tenants/{tenant_id}/audit", timeout=15.0)
    if ar.status_code == 200:
        entries = ar.json().get("entries", [])
        st.dataframe(entries, use_container_width=True)
