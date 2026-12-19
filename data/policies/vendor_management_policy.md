---
doc_id: POL-VENDOR
tenant_id: tenant-acme
title: Third-Party and Vendor Management Policy
doc_type: policy
owner: Third-Party Risk Management
version: "1.9"
review_date: "2026-07-25"
allowed_roles:
  - security_reviewer
  - compliance_lead
  - policy_admin
---

## 6.1 Vendor Security Due Diligence
All critical and high-risk third-party vendors and sub-processors undergo a formal security due diligence assessment (SIG Lite, SOC 2 Type II, or ISO 27001 review) prior to onboarding and annually thereafter. Status: Yes.

## 6.2 Sub-processor Inventory and Notification
Acme FinTech maintains an up-to-date published inventory of authorized sub-processors. Enterprise customers receive at least 30 days advance written notice before onboarding a new sub-processor processing customer data. Status: Yes.

## 6.3 Data Processing Agreements and Confidentiality
All vendors handling personal or confidential data must execute a Data Processing Agreement (DPA) containing confidentiality, breach-notification, and data-deletion obligations, aligned with PDPA and MAS TRM outsourcing expectations. Status: Yes.

## 6.4 Fourth-Party Risk Monitoring
Continuous automated threat monitoring covers direct Tier-1 vendors. Deep fourth-party sub-processor risk reviews beyond key cloud providers are currently performed on an ad-hoc basis rather than continuously. Status: Partial.

## 6.5 Vendor Exit and Data Return
Contracts with critical vendors include exit clauses requiring secure return or cryptographic deletion of Acme FinTech and customer data within 30 days of contract termination, confirmed by a deletion certificate. Status: Yes.
