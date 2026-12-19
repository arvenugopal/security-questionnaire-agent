# GCP Architecture Mapping

This reference build targets AWS (`ap-southeast-1`) in `terraform/`. Below is the equivalent Google Cloud Platform architecture for organizations standardized on GCP (`asia-southeast1` Singapore).

| Capability | AWS Reference (`ap-southeast-1`) | GCP Equivalent (`asia-southeast1`) | Notes |
| :--- | :--- | :--- | :--- |
| Foundation Model | Amazon Bedrock (Claude 3.5 Sonnet) | **Vertex AI** (Gemini 2.5 Pro / Claude on Vertex) | Switchable behind `ModelGateway` interface with zero change to LangGraph nodes |
| AI Guardrails (PII, Prompt Injection, Grounding) | Amazon Bedrock Guardrails | **Model Armor** + Sensitive Data Protection (DLP) | Redacts NRIC/FIN, email, phone; screens indirect prompt injection before retrieval/drafting |
| Embeddings | Amazon Titan Text Embeddings v2 | Vertex AI `text-embedding-005` | 384/768-dim normalized vectors stored with `pgvector` |
| API & Reviewer UI Runtime | Amazon ECS Fargate (private subnets) | **Cloud Run** (internal ingress + VPC connector) | Scale-to-zero option for dev; dedicated min instances for prod |
| Vector & Relational Store | Aurora PostgreSQL Serverless v2 (`pgvector`) | **Cloud SQL for PostgreSQL** (Enterprise Plus, `pgvector`) | Same SQLAlchemy + `pgvector` repository (`PgVectorStore`), tenant- and role-filtered |
| Document & Export Storage | Amazon S3 (versioned, KMS-encrypted) | **Cloud Storage** (uniform bucket-level access, CMEK) | Stores policy packs, uploaded `.xlsx`/`.docx`/`.pdf` forms, and filled exports |
| Encryption Keys | AWS KMS (CMK, annual rotation) | **Cloud KMS** (CMEK, 90/365-day rotation) | Encrypts Cloud SQL, GCS, Secret Manager, and Cloud Logging |
| Secrets Management | AWS Secrets Manager | **Secret Manager** | Holds database credentials and external API tokens |
| Control-Plane Audit | AWS CloudTrail + CloudWatch Logs | **Cloud Audit Logs** + Cloud Logging Sink | Supplements the application's SHA-256 hash-chained answer audit trail |
| Identity & Access | IAM Task Roles (least privilege) | Workload Identity Federation + per-service Service Accounts | Separate service accounts for API ingestion vs. UI |
