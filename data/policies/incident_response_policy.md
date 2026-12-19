---
doc_id: POL-IR
tenant_id: tenant-acme
title: Incident Response Policy
doc_type: policy
owner: SOC Operations
version: "2.5"
review_date: "2026-09-01"
allowed_roles:
  - security_reviewer
  - compliance_lead
  - policy_admin
---

## 5.1 Security Incident Response Plan
Acme FinTech maintains a documented Security Incident Response Plan covering triage, containment, eradication, recovery, and post-incident review. Tabletop exercises are executed semi-annually with engineering, legal, and communications teams. Status: Yes.

## 5.2 Breach Notification SLA
Affected enterprise customers are notified without undue delay and within 24 hours of confirming a severity-1 personal data breach. Regulatory filings under MAS TRM and Singapore PDPA follow applicable statutory timelines. Status: Yes.

## 5.3 Centralized SIEM Logging and Retention
All production infrastructure, authentication, and application security logs are forwarded to a centralized tamper-evident SIEM with automated alerting. Hot searchable logs are retained for 365 days and cold archived logs in WORM S3 storage for 4 additional years (5 years total), not 7 years hot. Status: Partial.

## 5.4 Dedicated 24x7 Security Operations Center
Security monitoring operates 24x7 via an outsourced Tier-1 managed SOC service backed by an internal on-call security engineering escalation rotation during business and after-hours windows. Status: Yes.

## 5.5 Forensic Evidence Preservation
Volatile memory snapshots, immutable audit trails, and network flow logs are preserved under documented chain-of-custody controls in a segregated forensic account during any severity-1 or severity-2 security investigation. Status: Yes.
