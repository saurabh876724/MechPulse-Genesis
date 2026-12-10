"""Maintenance recommendation engine public interface."""

from __future__ import annotations

from .evidence import EvidenceCollector, MachineEvidence
from .explanation import RecommendationExplainer
from .recommendation_service import RecommendationService
from .rules import RULES, RULE_VERSION, Rule, evaluate
from .trends import MIN_READINGS_FOR_TREND, analyse_trends

__all__ = [
    "EvidenceCollector",
    "MachineEvidence",
    "MIN_READINGS_FOR_TREND",
    "RULES",
    "RULE_VERSION",
    "RecommendationExplainer",
    "RecommendationService",
    "Rule",
    "analyse_trends",
    "evaluate",
]
