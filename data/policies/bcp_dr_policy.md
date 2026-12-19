---
doc_id: POL-BCPDR
tenant_id: tenant-acme
title: Business Continuity and Disaster Recovery Policy
doc_type: policy
owner: Resilience Engineering
version: "2.0"
review_date: "2026-05-20"
allowed_roles:
  - security_reviewer
  - compliance_lead
  - policy_admin
---

## 4.1 Recovery Objectives RTO and RPO
Tier-1 production systems target a Recovery Time Objective (RTO) of 4 hours and a Recovery Point Objective (RPO) of 15 minutes through automated multi-AZ database replication and point-in-time recovery. Status: Yes.

## 4.2 Automated Backups and Immutability
Encrypted automated backups run daily with continuous transaction log archiving. Backup snapshots are replicated cross-region and protected with immutable WORM retention policies (Object Lock / Vault Lock) for 35 days. Status: Yes.

## 4.3 Disaster Recovery Testing
Full failover and database restore exercises are conducted annually with documented post-exercise reports, lessons learned, and remediation tracking approved by executive leadership. Status: Yes.

## 4.4 High Availability Architecture
Production services are deployed across at least two Availability Zones in AWS ap-southeast-1 with automated health checks, load balancing, and zero-downtime rolling deployments. Status: Yes.

## 4.5 Active-Active Multi-Region Failover
Core services use active-active multi-AZ within Singapore (ap-southeast-1) with warm-standby backups in a secondary region, rather than active-active multi-region live traffic routing. Status: Partial.
