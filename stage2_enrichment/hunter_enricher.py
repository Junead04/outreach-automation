"""
stage2_enrichment/hunter_enricher.py
======================================
Enriches leads with email using Hunter.io's free API (fallback after Apollo).

Free plan: 25 email searches/month.
Sign up: https://hunter.io
Docs:    https://hunter.io/api-documentation/v2
"""

import time
import requests
from utils.logger import get_logger
from config.settings import HUNTER_API_KEY

logger = get_logger("hunter_enricher")

HUNTER_EMAIL_FINDER = "https://api.hunter.io/v2/email-finder"
HUNTER_DOMAIN_SEARCH = "https://api.hunter.io/v2/domain-search"


def find_company_domain(company: str) -> str | None:
    """Try to guess a company's domain from its name using Hunter's domain search."""
    if not HUNTER_API_KEY or HUNTER_API_KEY == "YOUR_HUNTER_KEY_HERE":
        return None

    for attempt in range(2):
        try:
            resp = requests.get(
                HUNTER_DOMAIN_SEARCH,
                params={"company": company, "api_key": HUNTER_API_KEY},
                timeout=20,
            )
            if resp.status_code == 200:
                data = resp.json()
                domain = data.get("data", {}).get("domain")
                if domain:
                    logger.debug(f"Hunter found domain for '{company}': {domain}")
                return domain
        except requests.RequestException as e:
            if attempt == 1:
                logger.warning(f"Hunter domain search failed after 2 attempts: {e}")
                return None
            logger.warning(f"Hunter domain attempt {attempt+1} failed, retrying...")
            time.sleep(3)

    return None


def enrich_lead(first_name: str, last_name: str, company: str, domain: str = "") -> dict:
    """
    Find email via Hunter.io Email Finder.
    If no domain provided, first attempts to resolve it from company name.

    Returns dict with keys: email, phone (always None — Hunter doesn't provide phone)
    """
    if not HUNTER_API_KEY or HUNTER_API_KEY == "YOUR_HUNTER_KEY_HERE":
        logger.warning("Hunter API key not set — skipping Hunter enrichment")
        return {"email": None, "phone": None}

    # Resolve domain if not given
    if not domain:
        domain = find_company_domain(company)

    if not domain:
        logger.debug(f"Hunter: no domain found for company '{company}', skipping")
        return {"email": None, "phone": None}

    for attempt in range(2):
        try:
            resp = requests.get(
                HUNTER_EMAIL_FINDER,
                params={
                    "domain": domain,
                    "first_name": first_name,
                    "last_name": last_name,
                    "api_key": HUNTER_API_KEY,
                },
                timeout=20,
            )

            if resp.status_code == 200:
                data = resp.json().get("data", {})
                email = data.get("email")
                confidence = data.get("score", 0)

                if email and confidence >= 50:
                    logger.info(
                        f"Hunter found email for {first_name} {last_name}: {email} "
                        f"(confidence: {confidence}%)"
                    )
                    return {"email": email, "phone": None}
                elif email:
                    logger.debug(
                        f"Hunter: low confidence ({confidence}%) for "
                        f"{first_name} {last_name} — skipping"
                    )
                    return {"email": None, "phone": None}
                else:
                    logger.debug(f"Hunter: no email found for {first_name} {last_name}")
                    return {"email": None, "phone": None}

            else:
                logger.warning(f"Hunter API error: {resp.status_code} {resp.text[:200]}")
                return {"email": None, "phone": None}

        except requests.RequestException as e:
            if attempt == 1:
                logger.error(f"Hunter failed after 2 attempts for {first_name} {last_name}: {e}")
                return {"email": None, "phone": None}
            logger.warning(f"Hunter attempt {attempt+1} failed, retrying in 3 seconds...")
            time.sleep(3)

    return {"email": None, "phone": None}