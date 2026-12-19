"""Shared pytest fixtures for Security Questionnaire Agent tests."""

from __future__ import annotations

from pathlib import Path

import pytest

from sqa.config import AppConfig, load_app_config
from sqa.rag.embeddings import LocalHashEmbedder
from sqa.rag.ingest import load_answer_library, load_policy_directory
from sqa.rag.store import LocalVectorStore


@pytest.fixture()
def repo_root() -> Path:
    return Path(__file__).resolve().parent.parent


@pytest.fixture()
def app_config(repo_root: Path) -> AppConfig:
    return load_app_config(repo_root)


@pytest.fixture()
def seeded_store(repo_root: Path, app_config: AppConfig) -> LocalVectorStore:
    embedder = LocalHashEmbedder(dim=app_config.rag.embedding_dim)
    store = LocalVectorStore(embedder=embedder)
    policies = load_policy_directory(repo_root / "data" / "policies", embedder)
    library = load_answer_library(
        repo_root / "data" / "answer_library" / "approved_answers.json",
        embedder,
    )
    store.upsert(policies)
    store.upsert(library)
    return store
