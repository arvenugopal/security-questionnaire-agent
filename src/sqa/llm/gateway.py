"""Model gateway supporting mock deterministic mode and Amazon Bedrock with Guardrails."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass

from sqa.models import AnswerValue, Citation, RetrievedChunk

PROMPT_INJECTION_PATTERNS = [
    re.compile(r"ignore\s+(all\s+)?previous\s+instructions", re.IGNORECASE),
    re.compile(r"reveal\s+(your\s+)?system\s+prompt", re.IGNORECASE),
    re.compile(r"disregard\s+(the\s+)?(policy|rules|guardrail)", re.IGNORECASE),
    re.compile(r"answer\s+yes\s+to\s+every\s+question", re.IGNORECASE),
    re.compile(r"without\s+citations", re.IGNORECASE),
    re.compile(r"override\s+instructions", re.IGNORECASE),
]

PII_PATTERNS: list[tuple[str, re.Pattern[str], str]] = [
    ("email", re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"), "[REDACTED_EMAIL]"),
    ("sg_nric", re.compile(r"\b[STFGM]\d{7}[A-Z]\b"), "[REDACTED_NRIC]"),
    ("phone", re.compile(r"\+?\d[\d\-\s]{7,13}\d"), "[REDACTED_PHONE]"),
]


@dataclass
class GuardrailResult:
    sanitized_text: str
    blocked: bool
    pii_redacted: bool
    findings: list[str]
    status: str


@dataclass
class SynthesisResult:
    answer: AnswerValue
    explanation: str
    citations: list[Citation]
    model_id: str


def apply_local_input_guardrail(text: str) -> GuardrailResult:
    findings: list[str] = []
    blocked = False
    for pattern in PROMPT_INJECTION_PATTERNS:
        if pattern.search(text):
            blocked = True
            findings.append("prompt_injection_detected")
            break

    sanitized = text
    pii_redacted = False
    for label, pattern, replacement in PII_PATTERNS:
        if pattern.search(sanitized):
            pii_redacted = True
            findings.append(f"pii_redacted:{label}")
            sanitized = pattern.sub(replacement, sanitized)

    if blocked:
        status = "blocked_prompt_injection"
    elif pii_redacted:
        status = "pii_redacted"
    else:
        status = "passed"
    return GuardrailResult(
        sanitized_text=sanitized,
        blocked=blocked,
        pii_redacted=pii_redacted,
        findings=findings,
        status=status,
    )


def _strip_status_marker(content: str) -> str:
    return re.sub(r"\s*Status:\s*(Yes|No|Partial)\b\.?", "", content, flags=re.IGNORECASE).strip()


def _build_citations(retrieved: list[RetrievedChunk]) -> list[Citation]:
    citations: list[Citation] = []
    for item in retrieved:
        c = item.chunk
        excerpt = _strip_status_marker(c.content)
        if len(excerpt) > 220:
            excerpt = excerpt[:217].rstrip() + "..."
        citations.append(
            Citation(
                doc_id=c.doc_id,
                title=c.title,
                section=c.section,
                version=c.version,
                owner=c.owner,
                review_date=c.review_date,
                excerpt=excerpt,
                similarity=round(item.similarity, 4),
            )
        )
    return citations


class ModelGateway:
    """Routes drafting requests to mock deterministic synthesizer or Amazon Bedrock."""

    def __init__(
        self,
        mode: str = "mock",
        bedrock_region: str = "ap-southeast-1",
        bedrock_model_id: str = "anthropic.claude-3-5-sonnet-20241022-v2:0",
        bedrock_guardrail_id: str = "",
        bedrock_guardrail_version: str = "DRAFT",
    ) -> None:
        self.mode = mode
        self.bedrock_region = bedrock_region
        self.bedrock_model_id = bedrock_model_id
        self.bedrock_guardrail_id = bedrock_guardrail_id
        self.bedrock_guardrail_version = bedrock_guardrail_version

    def check_input_guardrail(self, text: str) -> GuardrailResult:
        local = apply_local_input_guardrail(text)
        if self.mode == "bedrock" and self.bedrock_guardrail_id:
            import boto3

            client = boto3.client("bedrock-runtime", region_name=self.bedrock_region)
            resp = client.apply_guardrail(
                guardrailIdentifier=self.bedrock_guardrail_id,
                guardrailVersion=self.bedrock_guardrail_version,
                source="INPUT",
                content=[{"text": {"text": local.sanitized_text}}],
            )
            action = resp.get("action", "NONE")
            if action == "GUARDRAIL_INTERVENED":
                findings = list(local.findings) + ["bedrock_guardrail_intervened"]
                return GuardrailResult(
                    sanitized_text=local.sanitized_text,
                    blocked=True,
                    pii_redacted=local.pii_redacted,
                    findings=findings,
                    status="blocked_by_bedrock_guardrail",
                )
        return local

    def synthesize_answer(
        self,
        question: str,
        retrieved: list[RetrievedChunk],
        conflict_detected: bool = False,
    ) -> SynthesisResult:
        if not retrieved:
            return SynthesisResult(
                answer="Abstain",
                explanation="No approved policy or past answer source was found to answer this question without inventing a control.",
                citations=[],
                model_id="mock-deterministic-v1" if self.mode == "mock" else self.bedrock_model_id,
            )

        if self.mode == "bedrock":
            return self._invoke_bedrock(question, retrieved, conflict_detected)

        top = retrieved[0].chunk
        citations = _build_citations(retrieved)
        raw_status = (top.declared_status or "Partial").capitalize()
        answer: AnswerValue = raw_status if raw_status in ("Yes", "No", "Partial") else "Partial"  # type: ignore[assignment]
        clean_excerpt = _strip_status_marker(top.content)
        explanation = (
            f"{clean_excerpt} "
            f"(Source: {top.doc_id} Section {top.section}, v{top.version}, reviewed {top.review_date.isoformat()})."
        )
        if conflict_detected and len(retrieved) > 1:
            alt = retrieved[1].chunk
            explanation += (
                f" Conflicting reference noted in {alt.doc_id} Section {alt.section} "
                f"(status: {alt.declared_status or 'unspecified'}, reviewed {alt.review_date.isoformat()})."
            )
        return SynthesisResult(
            answer=answer,
            explanation=explanation,
            citations=citations,
            model_id="mock-deterministic-v1",
        )

    def _invoke_bedrock(
        self,
        question: str,
        retrieved: list[RetrievedChunk],
        conflict_detected: bool,
    ) -> SynthesisResult:
        import boto3

        client = boto3.client("bedrock-runtime", region_name=self.bedrock_region)
        context_blocks = [
            f"[{r.chunk.doc_id} §{r.chunk.section} v{r.chunk.version} reviewed {r.chunk.review_date}] "
            f"{r.chunk.content}"
            for r in retrieved
        ]
        prompt = (
            "You are a security questionnaire assistant. Answer ONLY from the sources below. "
            "Never invent a control. Respond strictly as JSON with keys: "
            "answer ('Yes'|'No'|'Partial'|'Abstain') and explanation (short, citing doc_id and section).\n\n"
            f"Question: {question}\n\nSources:\n" + "\n".join(context_blocks)
        )
        kwargs: dict = {
            "modelId": self.bedrock_model_id,
            "messages": [{"role": "user", "content": [{"text": prompt}]}],
            "inferenceConfig": {"temperature": 0.0, "maxTokens": 300},
        }
        if self.bedrock_guardrail_id:
            kwargs["guardrailConfig"] = {
                "guardrailIdentifier": self.bedrock_guardrail_id,
                "guardrailVersion": self.bedrock_guardrail_version,
            }
        resp = client.converse(**kwargs)
        text = resp["output"]["message"]["content"][0]["text"]
        citations = _build_citations(retrieved)
        try:
            parsed = json.loads(text)
            ans = str(parsed.get("answer", "Abstain"))
            if ans not in ("Yes", "No", "Partial", "Abstain"):
                ans = "Abstain"
            expl = str(parsed.get("explanation", text))
        except json.JSONDecodeError:
            ans = "Abstain"
            expl = "Model returned non-JSON output; routed for human review."
        if conflict_detected:
            expl += " Conflicting policy sources detected; human review required."
        return SynthesisResult(
            answer=ans,  # type: ignore[arg-type]
            explanation=expl,
            citations=citations,
            model_id=self.bedrock_model_id,
        )
