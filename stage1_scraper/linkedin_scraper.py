"""
stage1_scraper/linkedin_scraper.py
====================================
Scrapes LinkedIn profiles using scraper-mind/linkedin-profile-finder on Apify.

FULLY AUTOMATED — works with any keyword segment:
  - "CTO healthcare India"
  - "CEO fintech startup"
  - "VP Sales SaaS Bangalore"
  - "HR Manager IT company Mumbai"

No cookies required. Just set segment in command line and run.
Actor: https://apify.com/scraper-mind/linkedin-profile-finder
"""

import requests
import time
from utils.database import insert_lead, init_db
from utils.logger import get_logger
from config.settings import APIFY_API_TOKEN, APIFY_ACTOR_ID, SCRAPE_LIMIT

logger = get_logger("stage1_scraper")

APIFY_BASE = "https://api.apify.com/v2"


def run_scraper(segment: str, limit: int = None) -> list[dict]:
    """
    Run the Apify LinkedIn scraper for any search segment.

    Args:
        segment: Any keyword segment — "CTO healthcare India"
        limit:   Max number of profiles to return
    """
    limit = limit or SCRAPE_LIMIT

    # Split segment into keywords and country
    # e.g. "CTO healthcare India" → keywords="CTO healthcare", country="India"
    words        = segment.strip().split()
    country_keywords = ["India", "USA", "UK", "Australia", "Singapore",
                        "Canada", "Germany", "Dubai", "UAE", "France"]
    country      = ""
    keyword_part = segment

    for word in words:
        if word in country_keywords:
            country      = word
            keyword_part = segment.replace(word, "").strip()
            break

    logger.info(f"Starting LinkedIn scrape: segment='{segment}', limit={limit}")
    logger.info(f"Keywords: '{keyword_part}' | Country: '{country or 'Any'}'")

    # scraper-mind/linkedin-profile-finder input format
    actor_input = {
        "mode":          "search_profiles",
        "searchQuery":   keyword_part,
        "location":      country,
        "maxResults":    limit,
        "discoverEmails": True,
    }

    run_url = f"{APIFY_BASE}/acts/{APIFY_ACTOR_ID}/runs"
    headers = {"Authorization": f"Bearer {APIFY_API_TOKEN}"}

    logger.info(f"Calling Apify: {run_url}")
    logger.info("Launching actor...")

    resp = requests.post(run_url, json=actor_input, headers=headers, timeout=30)

    if resp.status_code not in (200, 201):
        logger.error(f"Failed to start actor: {resp.status_code} {resp.text}")
        return []

    run_id = resp.json()["data"]["id"]
    logger.info(f"Apify run started: {run_id}")

    # Poll until done (max 5 minutes)
    status_url = f"{APIFY_BASE}/actor-runs/{run_id}"
    for attempt in range(60):
        time.sleep(5)
        status_resp = requests.get(status_url, headers=headers, timeout=15)
        status      = status_resp.json()["data"]["status"]
        logger.info(f"Run status: {status} (attempt {attempt + 1})")
        if status == "SUCCEEDED":
            break
        if status in ("FAILED", "ABORTED", "TIMED-OUT"):
            logger.error(f"Apify run failed: {status}")
            return []
    else:
        logger.error("Timed out waiting for Apify run.")
        return []

    # Fetch results from dataset
    dataset_id = status_resp.json()["data"]["defaultDatasetId"]
    items_url  = f"{APIFY_BASE}/datasets/{dataset_id}/items?limit={limit}"
    items_resp = requests.get(items_url, headers=headers, timeout=30)
    profiles   = items_resp.json()

    logger.info(f"Fetched {len(profiles)} profiles from Apify")
    return profiles


def parse_and_save(profiles: list[dict], segment: str) -> int:
    """
    Normalise and save profiles to SQLite.
    Handles all field name variations from different actors.
    """
    saved = 0
    for p in profiles:
        full_name = (
            p.get("fullName") or
            p.get("name") or
            f"{p.get('firstName', '')} {p.get('lastName', '')}".strip() or
            "Unknown"
        )
        first_name = (
            p.get("firstName") or
            (full_name.split()[0] if full_name and full_name != "Unknown" else "")
        )
        last_name = (
            p.get("lastName") or
            (full_name.split()[-1] if full_name and " " in full_name else "")
        )
        linkedin_url = (
            p.get("linkedinUrl") or
            p.get("profileUrl")  or
            p.get("url")         or
            p.get("linkedInUrl") or
            p.get("profileLink") or
            ""
        )
        job_title = (
            p.get("title")       or
            p.get("headline")    or
            p.get("jobTitle")    or
            p.get("position")    or
            p.get("currentRole") or
            ""
        )
        company = (
            p.get("company")        or
            p.get("currentCompany") or
            p.get("companyName")    or
            p.get("organization")   or
            p.get("employer")       or
            p.get("current_company") or  # ← add this
            p.get("current_title")  or   # ← fallback
            ""
        )
        location = (
            p.get("location") or
            p.get("city")     or
            p.get("geo")      or
            p.get("country")  or
            ""
        )

        lead = {
            "full_name":      full_name,
            "first_name":     first_name,
            "last_name":      last_name,
            "job_title":      job_title,
            "company":        company,
            "location":       location,
            "linkedin_url":   linkedin_url,
            "scrape_segment": segment,
        }

        if not lead["linkedin_url"]:
            logger.warning(f"Skipping — no LinkedIn URL found: {full_name}")
            continue

        new_id = insert_lead(lead)
        if new_id:
            saved += 1
            logger.info(f"Saved #{new_id}: {full_name} @ {company} — {job_title}")
        else:
            logger.debug(f"Duplicate skipped: {full_name}")

    logger.info(f"Stage 1 done — {saved} new leads saved out of {len(profiles)} fetched")
    return saved


def scrape(segment: str, limit: int = None) -> int:
    """
    Main entry point — fully automated real LinkedIn scraping.

    Works with ANY segment. Examples:
        python main.py --segment "CTO healthcare India" --limit 10
        python main.py --segment "CEO fintech startup" --limit 5
        python main.py --segment "VP Sales SaaS Bangalore" --limit 20
        python main.py --segment "HR Manager IT company Mumbai" --limit 10
        python main.py --segment "Founder edtech" --limit 10
    """
    init_db()
    profiles = run_scraper(segment, limit)
    if not profiles:
        logger.warning("No profiles returned. Check Apify token and actor permissions.")
        return 0
    return parse_and_save(profiles, segment)


def scrape_demo(segment: str, limit: int = 10) -> int:
    """Demo mode — fake leads for testing without using API credits."""
    init_db()
    logger.info(f"DEMO MODE — inserting {limit} fake leads for segment: {segment}")
    demo_leads = [
        {"full_name": "Priya Sharma",   "first_name": "Priya",   "last_name": "Sharma",   "job_title": "CTO",                     "company": "HealthTech India",    "location": "Bangalore, India", "linkedin_url": "https://linkedin.com/in/priya-sharma-demo",   "scrape_segment": segment,"email": "priya.sharma@healthtech.in",    "stage": 2},
        {"full_name": "Arjun Mehta",    "first_name": "Arjun",   "last_name": "Mehta",    "job_title": "VP Engineering",          "company": "MedPlus Solutions",   "location": "Mumbai, India",    "linkedin_url": "https://linkedin.com/in/arjun-mehta-demo",    "scrape_segment": segment, "email": "arjun.mehta@medplus.co",        "stage": 2},
        {"full_name": "Sunita Rao",     "first_name": "Sunita",  "last_name": "Rao",      "job_title": "Chief Technology Officer", "company": "CareFirst Digital",   "location": "Hyderabad, India", "linkedin_url": "https://linkedin.com/in/sunita-rao-demo",     "scrape_segment": segment,"email": "sunita.rao@carefirst.com",      "stage": 2},
        {"full_name": "Vikram Nair",    "first_name": "Vikram",  "last_name": "Nair",     "job_title": "Head of Technology",      "company": "Apollo HealthCare",   "location": "Chennai, India",   "linkedin_url": "https://linkedin.com/in/vikram-nair-demo",    "scrape_segment": segment,"email": "vikram.nair@apollo.com",        "stage": 2},
        {"full_name": "Deepa Krishnan", "first_name": "Deepa",   "last_name": "Krishnan", "job_title": "CTO",                     "company": "Practo Technologies", "location": "Bangalore, India", "linkedin_url": "https://linkedin.com/in/deepa-krishnan-demo",  "scrape_segment": segment, "email": "deepa.krishnan@practo.com",        "stage": 2},
        {"full_name": "Rahul Gupta",    "first_name": "Rahul",   "last_name": "Gupta",    "job_title": "CTO",                     "company": "1mg Health",          "location": "Delhi, India",     "linkedin_url": "https://linkedin.com/in/rahul-gupta-demo",    "scrape_segment": segment,"email": "rahul.gupta@1mg.com",              "stage": 2},
        {"full_name": "Meera Pillai",   "first_name": "Meera",   "last_name": "Pillai",   "job_title": "VP Technology",           "company": "Manipal Hospitals",   "location": "Bangalore, India", "linkedin_url": "https://linkedin.com/in/meera-pillai-demo",   "scrape_segment": segment, "email": "meera.pillai@manipal.com",         "stage": 2},
        {"full_name": "Karthik Balaji", "first_name": "Karthik", "last_name": "Balaji",   "job_title": "Chief Digital Officer",   "company": "Fortis Healthcare",   "location": "Gurugram, India",  "linkedin_url": "https://linkedin.com/in/karthik-balaji-demo", "scrape_segment": segment, "email": "karthik.balaji@fortis.com",        "stage": 2},
        {"full_name": "Anjali Singh",   "first_name": "Anjali",  "last_name": "Singh",    "job_title": "CTO",                     "company": "Portea Medical",      "location": "Bangalore, India", "linkedin_url": "https://linkedin.com/in/anjali-singh-demo",   "scrape_segment": segment,"email": "anjali.singh@portea.com",          "stage": 2},
        {"full_name": "Suresh Kumar",   "first_name": "Suresh",  "last_name": "Kumar",    "job_title": "Head of IT",              "company": "Narayana Health",     "location": "Bangalore, India", "linkedin_url": "https://linkedin.com/in/suresh-kumar-demo",   "scrape_segment": segment,"email": "suresh.kumar@narayanahealth.org",  "stage": 2},
    ]
    saved = 0
    from utils.database import get_connection, USE_POSTGRES
    conn = get_connection()
    c = conn.cursor()
    for lead in demo_leads[:limit]:
        try:
            if USE_POSTGRES:
                c.execute("""
                    INSERT INTO leads
                    (full_name,first_name,last_name,job_title,company,
                    location,linkedin_url,scrape_segment,email,phone,stage)
                    VALUES (%(full_name)s,%(first_name)s,%(last_name)s,%(job_title)s,%(company)s,
                            %(location)s,%(linkedin_url)s,%(scrape_segment)s,%(email)s,%(phone)s,%(stage)s)
                    ON CONFLICT (linkedin_url) DO NOTHING
                """, {**lead, "phone": lead.get("phone","")})
            else:
                c.execute("""
                    INSERT OR IGNORE INTO leads
                    (full_name,first_name,last_name,job_title,company,
                    location,linkedin_url,scrape_segment,email,phone,stage)
                    VALUES (:full_name,:first_name,:last_name,:job_title,:company,
                            :location,:linkedin_url,:scrape_segment,:email,:phone,:stage)
                """, {**lead, "phone": lead.get("phone","")})
            saved += 1
        except Exception as e:
            logger.error(f"Demo lead insert error: {e}")
    conn.commit()
    conn.close()
    logger.info(f"Demo: inserted {saved} fake leads")
    return saved
