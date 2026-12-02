"""
GR Sarthi – Agent Router for Intent Classification.

Classifies incoming queries into one of:
- 'qa': factual question answering
- 'document_search': locating specific GR files/numbers
- 'summarization': document summary
- 'eligibility': conditions and citizen criteria
- 'comparison': comparing multiple resolutions
- 'general': greetings, general aid
"""

from __future__ import annotations

import logging
import re
from typing import Literal

logger = logging.getLogger("gr_sarthi.router")

IntentType = Literal[
    "qa",
    "document_search",
    "summarization",
    "eligibility",
    "comparison",
    "general",
]


class AgentRouter:
    """Classifies user queries to route them to the specialized agent."""

    def route(self, query: str) -> IntentType:
        q_lower = query.lower()

        # 1. Comparison Intent
        if any(w in q_lower for w in ["तुलना", "फरक", "compare", "comparison", "difference", "vs"]):
            return "comparison"

        # 2. Summarization Intent
        if any(w in q_lower for w in ["सारांश", "संक्षेप", "थोडक्यात", "summarize", "summary", "brief", "overview"]):
            return "summarization"

        # 3. Eligibility / Conditions Intent
        if any(w in q_lower for w in ["पात्रता", "अटी", "नियम", "कागदपत्रे", "eligibility", "condition", "criteria", "requirements"]):
            return "eligibility"

        # 4. Document Search Intent
        if any(w in q_lower for w in ["शोधा", "दाखवा", "यादी", "पीडीएफ", "search", "find", "list", "show me", "download"]):
            if any(w in q_lower for w in ["gr", "शासन निर्णय", "आदेश", "order", "pdf"]):
                return "document_search"

        # 5. Greetings / General
        if q_lower in ["hi", "hello", "hey", "नमस्ते", "नमस्कार", "हॅलो", "कोण आहेस", "who are you"]:
            return "general"

        # Default: Question Answering
        return "qa"
