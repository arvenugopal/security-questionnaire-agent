---
doc_id: POL-ACCESS
tenant_id: tenant-acme
title: Access Control Policy
doc_type: policy
owner: IAM Engineering
version: "3.1"
review_date: "2026-08-01"
allowed_roles:
  - security_reviewer
  - compliance_lead
  - policy_admin
---

## 2.1 Multi-Factor Authentication
Phishing-resistant multi-factor authentication (FIDO2/WebAuthn or SSO-enforced MFA) is mandatory for all employee corporate accounts, cloud console access, and remote administrative access to production environments. Status: Yes.

## 2.2 Least Privilege and RBAC
Access to production systems and sensitive customer repositories is granted strictly on a least-privilege, role-based access control (RBAC) model requiring documented manager and data-owner approval before provisioning. Status: Yes.

## 2.3 Quarterly Access Reviews
User access rights for privileged cloud roles, production databases, and source code repositories are reviewed quarterly by asset owners, with unused or stale entitlements revoked within 5 business days. Status: Yes.

## 2.4 Automated Offboarding
Upon employee termination or contractor engagement end, IAM integrates with the HR system to revoke SSO, VPN, and cloud console sessions automatically within 4 hours for voluntary exits and immediately for involuntary exits. Status: Yes.

## 2.5 Privileged Access Management and Break-Glass
Privileged administrative access uses just-in-time (JIT) elevation with a maximum 4-hour session duration and full session recording. Shared root or admin credentials are prohibited outside audited break-glass procedures. Status: Yes.

## 2.6 Personal BYOD Production Access
Personal unmanaged BYOD laptops are strictly prohibited from connecting directly to production databases, Kubernetes clusters, or internal administrative networks. Only MDM-enrolled corporate endpoints are permitted. Status: No.
