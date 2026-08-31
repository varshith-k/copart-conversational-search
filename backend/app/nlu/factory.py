"""Chooses an extractor from configuration."""

from __future__ import annotations

import logging

from app.config import Settings
from app.nlu.base import FilterExtractor
from app.nlu.rules import RuleBasedFilterExtractor

logger = logging.getLogger(__name__)


def build_extractor(settings: Settings) -> FilterExtractor:
    """Return the LLM extractor when configured, else the rule-based one.

    Any problem constructing the LLM client (missing optional dependency, bad
    configuration) degrades to rules rather than failing startup.
    """
    rules = RuleBasedFilterExtractor()
    if not settings.llm_enabled:
        return rules

    from app.nlu.llm import LlmFilterExtractor

    try:
        return LlmFilterExtractor(
            api_key=settings.anthropic_api_key or "",
            model=settings.llm_model,
            fallback=rules,
            timeout_seconds=settings.llm_timeout_seconds,
        )
    except ImportError:
        logger.warning(
            "COPART_LLM_PROVIDER is set but the 'anthropic' package is not installed "
            "(pip install -e '.[llm]'); using rule-based extraction"
        )
    except Exception:
        logger.exception("could not build the LLM extractor; using rule-based extraction")
    return rules
