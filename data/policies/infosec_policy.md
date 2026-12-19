---
doc_id: POL-INFOSEC
tenant_id: tenant-acme
title: Information Security Policy
doc_type: policy
owner: CISO Office
version: "2.4"
review_date: "2026-06-15"
allowed_roles:
  - security_reviewer
  - compliance_lead
  - policy_admin
---

## 1.1 Governance and Policy Review
Acme FinTech maintains a formal Information Security Management System (ISMS) aligned with ISO/IEC 27001:2022, SOC 2 Trust Services Criteria, and MAS TRM Guidelines. The CISO owns this policy, and executive management approves updates at least annually. Status: Yes.

## 1.2 Security Awareness and Training
All full-time employees and contractors complete mandatory information security awareness, phishing, and secure coding training during onboarding and annually thereafter. Completion rates are tracked by HR and must reach 100 percent within 30 days of hire. Status: Yes.

## 1.3 Vulnerability Management and Penetration Testing
Automated container, dependency, and SAST scans run on every pull request. External independent penetration tests are conducted at least annually on internet-facing applications, and critical findings must be remediated within 7 days. Status: Yes.

## 1.4 Bug Bounty Program
Acme FinTech operates a private, invite-only bug bounty program for vetted security researchers. It does not currently operate an unrestricted public bug bounty program. Status: Partial.

## 1.5 Data Loss Prevention
Automated Data Loss Prevention (DLP) rules inspect outbound corporate email and approved cloud storage repositories for sensitive patterns such as NRIC numbers and API keys. End-to-end encrypted mobile messaging apps are not inspected by automated DLP controls. Status: Partial.

## 1.6 Physical Data Center Audits
All production workloads run on Tier-1 cloud infrastructure (AWS ap-southeast-1). Physical data center security is validated by reviewing the cloud provider's annual SOC 2 Type II and ISO 27001 audit reports rather than conducting direct on-site inspections. Status: Partial.
