"""CLI entry point for Security Questionnaire Agent (sqa)."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from sqa.agents.workflow import QuestionnaireAgent
from sqa.config import load_app_config
from sqa.eval.runner import run_eval
from sqa.export.exporter import build_gap_summary, fill_excel_template, render_gap_markdown
from sqa.llm.gateway import ModelGateway
from sqa.parsers.questionnaire import parse_questionnaire
from sqa.rag.embeddings import LocalHashEmbedder
from sqa.rag.ingest import load_answer_library, load_policy_directory
from sqa.rag.store import LocalVectorStore
from sqa.storage.audit import AuditLogger
from sqa.storage.db import DatabaseStore


def _cmd_eval(args: argparse.Namespace) -> int:
    report = run_eval(llm_mode=args.llm_mode)
    print(json.dumps(report, indent=2))
    return 0 if report["passed"] else 1


def _cmd_run(args: argparse.Namespace) -> int:
    cfg = load_app_config()
    root = cfg.repo_root
    embedder = LocalHashEmbedder(dim=cfg.rag.embedding_dim)
    store = LocalVectorStore(embedder=embedder)
    store.upsert(load_policy_directory(root / "data" / "policies", embedder))
    store.upsert(load_answer_library(root / "data" / "answer_library" / "approved_answers.json", embedder))

    db = DatabaseStore(args.db)
    audit = AuditLogger(db)
    agent = QuestionnaireAgent(
        config=cfg,
        store=store,
        gateway=ModelGateway(mode=args.llm_mode),
        db=db,
        audit=audit,
    )
    qpath = Path(args.input)
    questions = parse_questionnaire(qpath, questionnaire_id=args.questionnaire_id or qpath.stem)
    answers = agent.run_questionnaire(questions, tenant_id=args.tenant, role=args.role)
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    if qpath.suffix.lower() == ".xlsx":
        fill_excel_template(qpath, answers, out_dir / f"{qpath.stem}_filled.xlsx")
    gaps = build_gap_summary(answers)
    (out_dir / f"{qpath.stem}_gaps.md").write_text(
        render_gap_markdown(gaps, qpath.stem), encoding="utf-8"
    )
    print(
        json.dumps(
            {
                "total": len(answers),
                "pending_review": sum(1 for a in answers if a.needs_review),
                "gaps": len(gaps),
                "audit_valid": audit.verify_chain(args.tenant)["valid"],
            },
            indent=2,
        )
    )
    return 0


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="sqa", description="Security Questionnaire Agent CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    p_eval = sub.add_parser("eval", help="Run the 50-question evaluation CI gate")
    p_eval.add_argument("--llm-mode", default="mock", choices=["mock", "bedrock"])
    p_eval.set_defaults(func=_cmd_eval)

    p_run = sub.add_parser("run", help="Process a vendor questionnaire (.xlsx/.docx/.pdf)")
    p_run.add_argument("--input", required=True, help="Path to questionnaire file")
    p_run.add_argument("--tenant", default="tenant-acme")
    p_run.add_argument("--role", default="security_reviewer")
    p_run.add_argument("--questionnaire-id", default="")
    p_run.add_argument("--llm-mode", default="mock", choices=["mock", "bedrock"])
    p_run.add_argument("--db", default="sqlite:///./sqa_local.db")
    p_run.add_argument("--out-dir", default="./exports")
    p_run.set_defaults(func=_cmd_run)

    args = parser.parse_args(argv)
    raise SystemExit(args.func(args))


if __name__ == "__main__":
    main(sys.argv[1:])
