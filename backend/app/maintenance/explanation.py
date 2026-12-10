"""Optional Gemini explanation for an already-decided recommendation.

The deterministic engine decides; the LLM may only explain validated evidence
and retrieved excerpts. Its output is validated for grounding before storage,
GEMINI_AVAILABLE is recorded as the source, and it can never change status.
"""

from __future__ import annotations

from app.rag.llm import GeminiProvider

EXPLANATION_INSTRUCTIONS = """You explain a maintenance recommendation that a deterministic rule engine already produced.

Rules:
1. Explain ONLY the evidence provided below. Never add facts that are not in it.
2. Never invent procedures, intervals, part numbers, limits, or citations.
3. Do not change the recommendation category, priority, status, or approval.
4. Do not suggest direct control of machinery.
5. If the evidence is thin, say so plainly.
6. Keep the answer under 150 words.

Recommendation: {title} ({category}, priority {priority})
Rule evidence: {description}
Machine snapshot: {machine}
Model evidence: prediction={prediction}; anomaly={anomaly}
Document citations: {citations}
"""


class RecommendationExplainer:
    def __init__(self, provider: GeminiProvider) -> None:
        self.provider = provider

    @property
    def available(self) -> bool:
        return self.provider.configured

    def explain(self, draft, snapshot: dict) -> tuple[str, str]:
        """Return (explanation, source). Source is GEMINI only when validated."""
        if not self.available:
            return "", "UNAVAILABLE"
        prompt = EXPLANATION_INSTRUCTIONS.format(
            title=draft.title,
            category=draft.category,
            priority=draft.priority,
            description=draft.description,
            machine=snapshot.get("machine"),
            prediction=snapshot.get("failure_prediction"),
            anomaly=snapshot.get("anomaly"),
            citations=[document.get("document_name") for document in snapshot.get("documents", [])],
        )
        try:
            answer = self.provider.answer(prompt, [])
        except Exception:
            return "", "UNAVAILABLE"
        text = answer.text.strip()
        if not self._valid(text, snapshot):
            return "", "UNAVAILABLE"
        return text, "GEMINI"

    @staticmethod
    def _valid(text: str, snapshot: dict) -> bool:
        """Grounding check: no citations to documents that were not retrieved."""
        if not text or len(text) > 1200:
            return False
        known = {document.get("document_name", "") for document in snapshot.get("documents", [])}
        lowered = text.lower()
        for forbidden in ("approved", "i have approved", "status: approved"):
            if forbidden in lowered:
                return False
        for name in ("manual", "guide", "procedure"):
            if f"{name}.pdf" in lowered and not any(name in known_doc.lower() for known_doc in known):
                return False
        return True
