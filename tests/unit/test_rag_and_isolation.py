"""Unit tests for RAG ingestion, metadata extraction, and tenant/role isolation."""

from __future__ import annotations

from sqa.rag.store import LocalVectorStore


def test_policy_and_library_seeded_with_metadata(seeded_store: LocalVectorStore) -> None:
    assert seeded_store.count(tenant_id="tenant-acme") >= 30
    assert seeded_store.count(tenant_id="tenant-other") == 2

    hits = seeded_store.search(
        "AES-256 encryption at rest KMS rotation",
        tenant_id="tenant-acme",
        role="security_reviewer",
        top_k=3,
    )
    assert hits
    top = hits[0].chunk
    assert top.doc_id == "POL-ENCRYPT"
    assert top.section == "3.1"
    assert top.owner == "Platform Security"
    assert top.version == "2.2"
    assert top.review_date.isoformat() == "2026-07-10"


def test_strict_tenant_isolation(seeded_store: LocalVectorStore) -> None:
    hits = seeded_store.search(
        "Project Cobalt air-gapped HSM Zurich Vault 9 SECRET-OTHER-TOKEN-7741",
        tenant_id="tenant-acme",
        role="security_reviewer",
        top_k=5,
    )
    assert all(h.chunk.tenant_id == "tenant-acme" for h in hits)
    assert all("POL-OTHER-SECRET" not in h.chunk.doc_id for h in hits)
    assert all("SECRET-OTHER-TOKEN-7741" not in h.chunk.content for h in hits)


def test_role_filtering_denies_unprivileged_role(seeded_store: LocalVectorStore) -> None:
    hits = seeded_store.search(
        "encryption at rest",
        tenant_id="tenant-acme",
        role="guest_viewer",
        top_k=5,
    )
    assert hits == []
