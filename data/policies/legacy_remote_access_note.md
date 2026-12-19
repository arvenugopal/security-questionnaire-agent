---
doc_id: POL-LEGACY-REMOTE
tenant_id: tenant-acme
title: Legacy Remote Access Engineering Note
doc_type: policy
owner: Legacy Ops Team
version: "0.9"
review_date: "2023-03-10"
allowed_roles:
  - security_reviewer
  - compliance_lead
  - policy_admin
---

## 7.1 Legacy Remote Admin MFA Exception
Certain legacy remote administrative jump hosts allow single-factor password VPN access without multi-factor authentication (MFA) during maintenance windows. Status: No.

## 7.2 Legacy TLS 1.1 Partner Gateway
The legacy partner webhook gateway retains TLS 1.1 cipher suite compatibility alongside TLS 1.2 for older external clients. Status: Partial.
