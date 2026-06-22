"""
config/settings.py — All configuration loaded from .env file.
"""

import os
from dotenv import load_dotenv

# Force reload .env every time
load_dotenv(override=True)

# ── Stage 1 ───────────────────────────────────────────────────────────────────
APIFY_API_TOKEN = os.getenv("APIFY_API_TOKEN", "YOUR_APIFY_TOKEN_HERE")
APIFY_ACTOR_ID  = os.getenv("APIFY_ACTOR_ID",  "2atkKH5LuF2AAPp3N")
SCRAPE_LIMIT    = int(os.getenv("SCRAPE_LIMIT", "50"))

# ── Stage 2 ───────────────────────────────────────────────────────────────────
APOLLO_API_KEY  = os.getenv("APOLLO_API_KEY", "YOUR_APOLLO_KEY_HERE")
HUNTER_API_KEY  = os.getenv("HUNTER_API_KEY", "YOUR_HUNTER_KEY_HERE")

# ── Stage 3 — LLM ─────────────────────────────────────────────────────────────
LLM_PROVIDER      = os.getenv("LLM_PROVIDER",      "groq")
GROQ_API_KEY      = os.getenv("GROQ_API_KEY",      "YOUR_GROQ_KEY_HERE")
GROQ_MODEL        = os.getenv("GROQ_MODEL",        "llama-3.1-8b-instant")
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "YOUR_ANTHROPIC_KEY_HERE")
OPENAI_API_KEY    = os.getenv("OPENAI_API_KEY",    "YOUR_OPENAI_KEY_HERE")

# ── Your details ──────────────────────────────────────────────────────────────
YOUR_NAME    = os.getenv("YOUR_NAME",    "Your Name")
YOUR_COMPANY = os.getenv("YOUR_COMPANY", "Your Company")
YOUR_PRODUCT = os.getenv("YOUR_PRODUCT", "a B2B SaaS platform that automates sales workflows")

# ── Email ─────────────────────────────────────────────────────────────────────
GMAIL_ADDRESS      = os.getenv("GMAIL_ADDRESS",      "your@gmail.com")
GMAIL_APP_PASSWORD = os.getenv("GMAIL_APP_PASSWORD", "YOUR_APP_PASSWORD")
GMAIL_DAILY_LIMIT  = int(os.getenv("GMAIL_DAILY_LIMIT", "50"))

# ── WhatsApp ──────────────────────────────────────────────────────────────────
WHATSAPP_TOKEN    = os.getenv("WHATSAPP_TOKEN",    "YOUR_WHATSAPP_TOKEN")
WHATSAPP_PHONE_ID = os.getenv("WHATSAPP_PHONE_ID", "YOUR_PHONE_NUMBER_ID")

# ── Pipeline behaviour ────────────────────────────────────────────────────────
AUTO_SEND          = os.getenv("AUTO_SEND", "false").lower().strip() == "true"
SEND_DELAY_SECONDS = int(os.getenv("SEND_DELAY_SECONDS", "30"))
DATABASE_PATH      = os.getenv("DATABASE_PATH", "database/leads.db")
DATABASE_URL       = os.getenv("DATABASE_URL", "")  # if set -> Postgres (Streamlit Cloud), else SQLite locally
LOG_PATH           = os.getenv("LOG_PATH",      "logs/pipeline.log")
