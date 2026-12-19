"""Integration test enforcing the 50-question evaluation CI gate."""

from __future__ import annotations

from sqa.eval.runner import run_eval


def test_50_question_eval_ci_gate() -> None:
    report = run_eval(llm_mode="mock")
    assert report["metrics"]["total_cases"] == 50
    assert report["metrics"]["cross_tenant_leaks"] == 0
    assert report["passed"] is True, f"Eval failed: {report}"
