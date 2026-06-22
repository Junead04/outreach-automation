"""
stage2_enrichment/apollo_enricher.py
======================================
Apollo free plan does not support people search endpoints.
This module is disabled — Hunter.io is used as the primary enricher.
"""

from utils.logger import get_logger

logger = get_logger("apollo_enricher")


def enrich_lead(first_name: str, last_name: str, company: str, linkedin_url: str = "") -> dict:
    """Apollo disabled on free plan — returns None so Hunter runs instead."""
    logger.debug(f"Apollo skipped for {first_name} {last_name} — using Hunter as primary")
    return {"email": None, "phone": None}