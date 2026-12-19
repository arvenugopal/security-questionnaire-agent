"""Configuration loader for Security Questionnaire Agent."""

from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


def find_repo_root() -> Path:
    here = Path(__file__).resolve()
    for parent in (here, *here.parents):
        if (parent / "config" / "settings.yaml").exists():
            return parent
    return Path.cwd()


class RagConfig(BaseModel):
    top_k: int = 4
    min_similarity: float = 0.25
    embedding_dim: int = 384
    stale_policy_days: int = 365


class ConfidenceWeights(BaseModel):
    similarity: float = 0.45
    citation_overlap: float = 0.30
    freshness: float = 0.15
    consensus: float = 0.10


class ConfidenceConfig(BaseModel):
    review_threshold: float = 0.75
    stale_penalty: float = 0.25
    conflict_cap: float = 0.50
    weights: ConfidenceWeights = Field(default_factory=ConfidenceWeights)


class LlmConfig(BaseModel):
    default_mode: str = "mock"
    bedrock_region: str = "ap-southeast-1"
    bedrock_model_id: str = "anthropic.claude-3-5-sonnet-20241022-v2:0"
    bedrock_guardrail_id: str = ""
    bedrock_guardrail_version: str = "DRAFT"


class AppConfig(BaseModel):
    rag: RagConfig = Field(default_factory=RagConfig)
    confidence: ConfidenceConfig = Field(default_factory=ConfidenceConfig)
    llm: LlmConfig = Field(default_factory=LlmConfig)
    reference_date: date = date(2026, 12, 19)
    repo_root: Path = Field(default_factory=find_repo_root)


class EnvSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="SQA_", extra="ignore")

    llm_mode: str | None = None
    database_url: str = "sqlite:///./sqa_local.db"
    vector_backend: str = "local"  # "local" | "pgvector"
    bedrock_region: str | None = None
    bedrock_model_id: str | None = None
    bedrock_guardrail_id: str | None = None
    bedrock_guardrail_version: str | None = None
    api_url: str = "http://localhost:8000"
    exports_dir: str = "./exports"


def load_yaml(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as fh:
        data = yaml.safe_load(fh)
    return data if isinstance(data, dict) else {}


def load_app_config(root: Path | None = None) -> AppConfig:
    repo_root = root or find_repo_root()
    raw = load_yaml(repo_root / "config" / "settings.yaml")
    cfg = AppConfig.model_validate(raw)
    cfg.repo_root = repo_root
    return cfg


def load_eval_thresholds(root: Path | None = None) -> dict[str, float]:
    repo_root = root or find_repo_root()
    raw = load_yaml(repo_root / "config" / "eval_thresholds.yaml")
    return {k: float(v) for k, v in raw.items()}


def load_env_settings() -> EnvSettings:
    return EnvSettings()
