---
doc_id: POL-ENCRYPT
tenant_id: tenant-acme
title: Encryption and Key Management Policy
doc_type: policy
owner: Platform Security
version: "2.2"
review_date: "2026-07-10"
allowed_roles:
  - security_reviewer
  - compliance_lead
  - policy_admin
---

## 3.1 Encryption at Rest
All production databases, object storage buckets, EBS volumes, and backups are encrypted at rest using AES-256 with customer-managed AWS KMS keys and automatic annual key rotation enabled. Status: Yes.

## 3.2 Encryption in Transit
All external and internal service-to-service network traffic containing confidential or customer data is encrypted in transit using TLS 1.2 or TLS 1.3 with strong cipher suites. Legacy protocols such as SSL, TLS 1.0, and TLS 1.1 are disabled on all production endpoints. Status: Yes.

## 3.3 Secrets Management
Application credentials, API tokens, and database passwords are stored exclusively in AWS Secrets Manager with automated rotation every 90 days. Hard-coded secrets in source repositories are blocked by CI secret scanning. Status: Yes.

## 3.4 Customer-Managed BYOK Keys
Bring-Your-Own-Key (BYOK) customer-managed encryption keys are not supported on the multi-tenant starter tier. Dedicated enterprise single-tenant deployments may request BYOK under a custom addendum. Status: No.

## 3.5 Raw Payment Card Storage
Acme FinTech does not store raw payment card CVV, CVC, or PIN data anywhere in its environment. Payment card processing is delegated to a PCI DSS Level 1 tokenized processor. Status: No.
