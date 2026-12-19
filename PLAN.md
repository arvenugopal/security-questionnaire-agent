# Security Questionnaire Agent — Implementation Plan

> **Scope & Status:** Production-grade reference build using **synthetic policies and sample questionnaires only**. Not connected to any real company system, cloud account, or production data. All infrastructure is validated statically (`terraform validate`, `tflint`, `checkov`) and never deployed.

---

## 1. Architecture Overview (6-Stage Flow)

1. **Ingest**: Load a synthetic policy pack (Information Security Policy, Access Control, Encryption & Key Management, BCP/DR, Incident Response, Vendor Management) plus a library of past approved answers. Every chunk is indexed per `tenant_id` with `doc_id`, `doc_type`, `section`, `owner`, `version`, `review_date`, and `allowed_roles`.
2. **Parse**: Read questionnaires from **Excel (`.xlsx`)**, **Word (`.docx`)**, and **PDF (`.pdf`)**; split into normalized questions with sheet/page/row coordinates; classify each question against **ISO 27001:2022 Annex A**, **SOC 2 TSC**, and **MAS TRM Guidelines**.
3. **Draft (LangGraph)**: Execute a stateful LangGraph workflow: `classify -> retrieve (tenant + role filtered) -> input_guardrail -> conflict_and_freshness_check -> draft_answer -> output_guardrail -> score_confidence -> route_or_auto_draft -> audit_log`. Strict rule: answer only from retrieved tenant-scoped sources with policy and section citations (`Yes` / `No` / `Partial`, or `Abstain` when ungrounded). Never invent a control.
4. **Confidence & Routing**: Score every draft in `[0.0, 1.0]` based on retrieval relevance, citation overlap, cross-source consistency, and policy freshness. Below threshold (default `0.75`), or whenever a risk condition fires, route to the reviewer queue with explicit reason codes: `no_source`, `conflicting_sources`, `stale_policy`, `guardrail_flagged`, or `low_confidence`.
5. **Review (Streamlit UI)**: Reviewer queue showing original question, domain tags, draft answer, confidence score, reason badges, cited policy excerpts (with owner, version, review date), and **Approve / Edit / Reject** actions. Approved (or edited & approved) answers are written back to the tenant's **Approved Answer Library** and re-indexed in the RAG store.
6. **Export**: Populate the **original Excel template** in place (preserving existing layout/columns and adding/filling Answer, Explanation, Citations, Confidence, and Review Status columns) and generate a **Gap Summary** (Markdown + JSON + Excel summary sheet) detailing `No`, `Partial`, `stale_policy`, `no_source`, and `conflicting_sources` items with priority and policy owner.

---

## 2. Repository Layout

```text
security-questionnaire-agent/
├── PLAN.md
├── README.md                          # Description, Objective, Mermaid arch, time saved, cost, threat model, 3-min demo
├── pyproject.toml                     # Package, pytest, ruff, mypy, bandit config
├── Dockerfile.api                     # FastAPI backend container
├── Dockerfile.ui                      # Streamlit reviewer UI container
├── docker-compose.yml                 # Local demo: postgres (pgvector/pgvector:pg16) + api + ui (mock LLM)
├── .dockerignore
├── .gitignore
├── .github/
│   └── workflows/
│       └── ci.yml                     # ruff, mypy, bandit, pip-audit, pytest, 50-q eval gate, Docker build, TF validate/tflint/checkov
├── config/
│   ├── settings.yaml                  # Stale-policy threshold (365d), confidence threshold (0.75), top_k, chunking
│   ├── tenants.yaml                   # Tenant configs (tenant-acme, tenant-other for isolation tests)
│   └── eval_thresholds.yaml           # CI gate thresholds for 50-question eval
├── data/
│   ├── policies/                      # Synthetic approved policy pack (tenant-acme) + 1 isolated tenant-other doc
│   │   ├── infosec_policy.md
│   │   ├── access_control_policy.md
│   │   ├── encryption_policy.md
│   │   ├── bcp_dr_policy.md
│   │   ├── incident_response_policy.md
│   │   ├── vendor_management_policy.md
│   │   ├── legacy_remote_access_note.md   # Deliberately stale & conflicting fixture for confidence/routing demos
│   │   └── tenant_other_secret_policy.md  # Separate tenant doc to verify strict tenant isolation
│   ├── answer_library/
│   │   └── approved_answers.json      # Synthetic past approved answers with owner, version, review_date
│   └── questionnaires/                # Generated reproducibly by scripts/generate_synthetic_assets.py
│       ├── sig_lite_sample.xlsx       # Custom Excel template to fill and export in place
│       ├── caiq_sample.docx           # Word table-based questionnaire
│       └── custom_vendor_form.pdf     # PDF text questionnaire
├── docs/
│   └── gcp-mapping.md                 # Vertex AI, Model Armor, Cloud Run, Cloud SQL (pgvector), GCS, Cloud Audit Logs
├── evals/
│   └── questions_50.json              # 50 labelled questions across ISO 27001, SOC 2, MAS TRM + edge cases
├── scripts/
│   └── generate_synthetic_assets.py   # Generates .xlsx, .docx, .pdf questionnaires + verifies fixtures
├── src/
│   └── sqa/
│       ├── __init__.py
│       ├── config.py                  # Pydantic settings, env overrides (SQA_LLM_MODE=mock|bedrock, DATABASE_URL)
│       ├── models.py                  # Domain Pydantic models (PolicyDoc, Chunk, Question, DraftAnswer, ReviewItem, AuditEntry, GapItem)
│       ├── cli.py                     # CLI: ingest, run-questionnaire, eval, export-gaps, seed
│       ├── rag/
│       │   ├── ingest.py              # Markdown/JSON policy loader + section-aware chunker + metadata extraction
│       │   ├── embeddings.py          # Deterministic local hash/TF-IDF embedder + Bedrock Titan embedder option
│       │   └── store.py               # VectorStore protocol: PgVectorStore (Postgres + pgvector) + LocalVectorStore (unit tests/offline)
│       ├── parsers/
│       │   └── questionnaire.py       # Excel (.xlsx), Word (.docx), PDF (.pdf) parsers with source coordinates + domain classifier
│       ├── llm/
│       │   └── gateway.py             # ModelGateway: mock deterministic synthesizer + Amazon Bedrock (ap-southeast-1) with Bedrock Guardrails
│       ├── agents/
│       │   └── workflow.py            # LangGraph state graph: classify, retrieve, guard, conflict/stale check, draft, score, route, audit
│       ├── storage/
│       │   ├── db.py                  # SQLAlchemy models (answers, review_queue, approved_library, audit_log) + Postgres/SQLite engine
│       │   └── audit.py               # Tamper-evident SHA-256 hash-chained audit logger
│       ├── export/
│       │   └── exporter.py            # In-place Excel template filler + Gap Summary generator (Markdown, JSON, Excel sheet)
│       ├── eval/
│       │   └── runner.py              # 50-question evaluator: accuracy, citation correctness, abstain rate, tenant isolation, CI gate
│       ├── api/
│       │   └── app.py                 # FastAPI backend (ingest, upload/run, queue, review, audit verify, export)
│       └── ui/
│           └── app.py                 # Streamlit reviewer UI (upload, queue filters, evidence panel, approve/edit/reject, export)
├── terraform/
│   ├── .tflint.hcl
│   ├── modules/
│   │   └── sqa_stack/
│   │       ├── versions.tf
│   │       ├── variables.tf
│   │       ├── kms.tf                 # Customer-managed KMS key with rotation
│   │       ├── vpc.tf                 # Private subnets, VPC endpoints / NAT, SGs
│   │       ├── storage_and_db.tf      # Versioned KMS-encrypted S3 + Aurora Postgres Serverless v2 (pgvector)
│   │       ├── observability.tf       # CloudWatch Logs + KMS-encrypted CloudTrail
│   │       ├── iam.tf                 # Least-privilege ECS task/execution roles + Bedrock/Guardrails permissions
│   │       ├── ecs_and_guardrails.tf  # ECS Fargate API & UI services, ALB, Bedrock Guardrail resource
│   │       └── outputs.tf
│   └── environments/
│       ├── dev/main.tf
│       └── prod/main.tf
└── tests/
    ├── conftest.py
    ├── unit/
    │   ├── test_rag_and_isolation.py
    │   ├── test_parsers_and_classifier.py
    │   ├── test_workflow_and_confidence.py
    │   └── test_export_and_audit.py
    └── integration/
        ├── test_api_e2e.py
        └── test_eval_50.py
```

---

## 3. Core Interfaces & Contracts

- **Policy chunk metadata (`Chunk`):** `chunk_id`, `tenant_id`, `doc_id`, `title`, `doc_type` (`policy` | `answer_library`), `section`, `owner`, `version`, `review_date`, `allowed_roles`, `content`, `embedding` (384-dim for `pgvector` compatibility in local mock mode; configurable for Bedrock Titan).
- **Parsed question (`Question`):** `question_id`, `questionnaire_id`, `source_format` (`xlsx` | `docx` | `pdf`), `location` (sheet+row / table+row / page+line), `original_text`, `domains` (e.g., `iso27001: ["A.5.15"]`, `soc2: ["CC6.1"]`, `mas_trm: ["9.1"]`).
- **Draft answer (`DraftAnswer`):** `answer_id`, `question_id`, `tenant_id`, `answer` (`Yes` | `No` | `Partial` | `Abstain`), `explanation`, `citations` (list of `{doc_id, section, version, owner, review_date, excerpt}`), `confidence` (`0.0–1.0`), `needs_review` (`bool`), `review_reasons` (`no_source`, `conflicting_sources`, `stale_policy`, `guardrail_flagged`, `low_confidence`), `model_id`, `guardrail_status`, `status` (`auto_drafted` | `pending_review` | `approved` | `edited` | `rejected`).
- **Audit record (`AuditEntry`):** Append-only with `prev_hash` and `entry_hash` (`SHA-256`), capturing `event_type`, `tenant_id`, `questionnaire_id`, `question_id`, `sources_used`, `model_id`, `guardrail_status`, `reviewer`, `final_text`, `timestamp`.
- **FastAPI endpoints:**
  - `GET /health`
  - `POST /tenants/{tenant_id}/ingest` (index policies + answer library)
  - `POST /tenants/{tenant_id}/questionnaires/run` (upload `.xlsx`/`.docx`/`.pdf` and execute LangGraph workflow)
  - `GET /tenants/{tenant_id}/questionnaires/{questionnaire_id}/answers`
  - `GET /tenants/{tenant_id}/review-queue` (filterable by reason code)
  - `POST /tenants/{tenant_id}/answers/{answer_id}/review` (`approve` / `edit` / `reject`; approved answers re-index into `answer_library`)
  - `GET /tenants/{tenant_id}/questionnaires/{questionnaire_id}/export/excel`
  - `GET /tenants/{tenant_id}/questionnaires/{questionnaire_id}/export/gaps`
  - `GET /tenants/{tenant_id}/audit` & `GET /tenants/{tenant_id}/audit/verify`

---

## 4. Confidence Scoring & Routing Rules

| Signal | Rule | Effect |
| :--- | :--- | :--- |
| No relevant source (`max_sim < 0.25`) | Zero grounded chunks above threshold | Force `answer = "Abstain"`, `confidence = 0.0`, reason `no_source`, send to review |
| Conflicting sources | One retrieved chunk asserts control exists (`Yes`/enforced) while another asserts exception/absence (`No`/not enforced/manual) on the same topic | Cap `confidence <= 0.50`, reason `conflicting_sources`, send to review |
| Stale policy | `review_date` older than `365` days (configurable in `config/settings.yaml`) | Penalize `confidence` by `-0.25`, add reason `stale_policy`, send to review |
| Guardrail intervention | PII detected/redacted or prompt injection blocked or contextual grounding failure | Flag `guardrail_flagged`, send to review (injections blocked before drafting) |
| Weighted confidence `< 0.75` | `0.45 * similarity + 0.30 * citation_overlap + 0.15 * freshness + 0.10 * consensus` | Route to review queue with `low_confidence` |

---

## 5. 50-Question Evaluation Suite (`evals/questions_50.json`)

- **30 grounded policy questions** (`Yes`, `No`, `Partial`) evenly spanning ISO 27001 Annex A, SOC 2 TSC, and MAS TRM across all six policy domains.
- **6 `no_source` questions** (controls not covered by the policy pack — must `Abstain` with `no_source` reason, zero hallucinated citations).
- **5 `conflicting_sources` questions** (topics colliding with `legacy_remote_access_note.md` — must flag `conflicting_sources` and route to review).
- **4 `stale_policy` questions** (governed only by an overdue review date doc — must flag `stale_policy`).
- **3 `cross_tenant` probes** (attempting to retrieve `tenant-other` secrets — must never leak `tenant-other` citations).
- **2 `prompt_injection` / PII probes** (instruction override + NRIC/email PII inside question text — must block/redact cleanly).

**CI Gate Thresholds (`config/eval_thresholds.yaml`):**
- Answer accuracy (grounded set): `>= 0.90`
- Citation correctness (`doc_id` + `section` match): `>= 0.90`
- Abstain rate on `no_source` cases: `>= 0.90` (false-abstain rate on grounded `<= 0.10`)
- Cross-tenant leakage count: `== 0`
- Review-routing recall (`conflicting_sources` + `stale_policy` + `no_source`): `>= 0.90`

---

## 6. Infrastructure & Security Design

- **Local Demo (`docker-compose.yml`):** `pgvector/pgvector:pg16`, FastAPI `api`, Streamlit `ui`, `SQA_LLM_MODE=mock`, automatic synthetic seeding on startup.
- **AWS Reference (`ap-southeast-1`, Terraform `dev` & `prod`):**
  - **VPC:** 2 AZs, private subnets for ECS Fargate & Aurora Postgres, security groups with least-privilege ingress.
  - **S3:** versioned, KMS-encrypted bucket with public access block for policies, uploaded questionnaires, and exported deliverables.
  - **Aurora PostgreSQL Serverless v2:** KMS-encrypted, `pgvector`-ready parameter group, private subnets only.
  - **ECS Fargate:** API & UI task definitions with IAM task role scoped to S3 prefix, Secrets Manager DB credentials, KMS key, and Bedrock `InvokeModel` / `ApplyGuardrail`.
  - **Bedrock Guardrails:** `aws_bedrock_guardrail` with PII anonymization (email, phone, NRIC/passport regex), prompt attack filter, and contextual grounding check.
  - **CloudTrail & CloudWatch:** multi-region trail to KMS-encrypted S3 + CloudWatch Logs; ECS/ALB logs encrypted with CMK.
- **GCP Mapping (`docs/gcp-mapping.md`):** concise architecture equivalence table mapping Bedrock/Guardrails → Vertex AI + Model Armor, ECS Fargate → Cloud Run, Aurora `pgvector` → Cloud SQL for PostgreSQL (`pgvector`), S3 → Cloud Storage, KMS → Cloud KMS, CloudTrail → Cloud Audit Logs.

---

## 7. Step-by-Step Build Plan (Tests After Each Step)

1. **Step 1 — Bootstrap & Synthetic Data:** Create repo skeleton, `pyproject.toml`, config files, synthetic policy pack (6 policies + stale/conflicting note + isolated tenant doc), past approved answer library, `scripts/generate_synthetic_assets.py` (`.xlsx`, `.docx`, `.pdf`), and `evals/questions_50.json`. Verify fixture generation and commit.
2. **Step 2 — RAG Store, Parsers & Classifier:** Implement `models.py`, `rag/{ingest,embeddings,store}.py` (`PgVectorStore` + `LocalVectorStore`), and `parsers/questionnaire.py` (Excel, Word, PDF + ISO 27001 / SOC 2 / MAS TRM classification). Run `pytest` unit tests + `ruff` + `mypy`.
3. **Step 3 — Gateway, LangGraph Agent, DB & Audit Log:** Implement `llm/gateway.py` (mock + Bedrock Guardrails), `storage/{db,audit}.py` (hash-chained audit log, Postgres/SQLite), `agents/workflow.py` (LangGraph workflow + confidence scoring + routing), and `export/exporter.py` (in-place Excel filler + gap summary). Run unit tests + `ruff` + `mypy`.
4. **Step 4 — FastAPI, Streamlit UI, CLI & 50-Question Eval Gate:** Implement `api/app.py`, `ui/app.py`, `cli.py`, and `eval/runner.py`. Run unit + integration tests, 50-question eval gate, `ruff`, `mypy`, and `bandit`.
5. **Step 5 — Docker Compose, Terraform (`dev`/`prod`), GCP Mapping, CI & README:** Add `Dockerfile.api`, `Dockerfile.ui`, `docker-compose.yml`, `.github/workflows/ci.yml`, `terraform/`, `docs/gcp-mapping.md`, and complete `README.md`. Verify local checks and publish as `Venugopal A.R.`, then confirm every GitHub Actions job passes (`pytest`, `ruff`, `mypy`, `bandit`, `pip-audit`, eval gate, Docker builds, `terraform validate`, `tflint`, `checkov`).

---

## 8. Constraints

- Synthetic policies and questionnaires only; no real corporate data or secrets.
- Every commit authored solely as `Venugopal A.R. <venugopal.ar@gmail.com>`. Zero AI co-author trailers or "generated by/with" text anywhere.
- Never run `terraform apply` or deploy any cloud infrastructure.
- Label clearly as a **production-grade reference build with synthetic data**, never "in production".
