"""
stage3_outreach/message_generator.py
======================================
Generates personalised outreach messages using Groq (free), Claude, or GPT-3.5.

Each message is tailored to the lead's name, title, and company.
Messages are saved to the DB as drafts — not sent until you approve.

LLM_PROVIDER options (set in .env):
  groq       — FREE, fastest, no credit card needed (Llama 3.1 / Mixtral)
  anthropic  — Best quality, ~Rs 0.15/message
  openai     — Alternative, ~Rs 0.12/message
"""

from utils.logger import get_logger
from config.settings import (
    LLM_PROVIDER, GROQ_API_KEY, GROQ_MODEL,
    ANTHROPIC_API_KEY, OPENAI_API_KEY,
    YOUR_NAME, YOUR_COMPANY, YOUR_PRODUCT
)

logger = get_logger("message_generator")


SYSTEM_PROMPT = f"""You are a helpful assistant that writes concise, personalised B2B cold outreach messages.

Rules:
- Keep the message under 120 words
- Sound human, warm, and direct — not salesy
- Reference their title and company naturally
- End with a soft call to action (15-minute call, quick reply)
- Never use buzzwords like "synergy", "leverage", "disruptive"
- Sign off with the sender's name

Sender: {YOUR_NAME} from {YOUR_COMPANY}
Product: {YOUR_PRODUCT}
"""


def _build_prompt(lead: dict, channel: str) -> str:
    name  = lead.get("first_name") or lead.get("full_name", "there")
    title = lead.get("job_title", "")
    company = lead.get("company", "")

    channel_note = {
        "email":    "Write a cold outreach EMAIL. Include a subject line on the first line prefixed with 'Subject: '",
        "whatsapp": "Write a short WhatsApp message (under 80 words). Conversational tone, no subject line.",
        "linkedin": "Write a LinkedIn connection request message (under 300 characters). Very brief.",
    }.get(channel, "Write a short outreach message.")

    return (
        f"{channel_note}\n\n"
        f"Recipient:\n"
        f"  Name: {name}\n"
        f"  Title: {title}\n"
        f"  Company: {company}\n\n"
        f"Generate the message now."
    )


# ── Groq ──────────────────────────────────────────────────────────────────────

def generate_with_groq(lead: dict, channel: str) -> dict:
    """
    Generate message using Groq API (FREE).
    Groq uses the same OpenAI-compatible API format.
    Supported models: llama-3.1-8b-instant, llama-3.1-70b-versatile,
                      mixtral-8x7b-32768, gemma2-9b-it
    """
    try:
        from openai import OpenAI
    except ImportError:
        logger.error("openai package not installed. Run: pip install openai")
        return {"subject": "", "body": ""}

    # Groq uses OpenAI-compatible API — just point base_url to Groq
    client = OpenAI(
        api_key=GROQ_API_KEY,
        base_url="https://api.groq.com/openai/v1",
    )
    prompt = _build_prompt(lead, channel)

    response = client.chat.completions.create(
        model=GROQ_MODEL,
        max_tokens=400,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user",   "content": prompt},
        ],
    )
    raw = response.choices[0].message.content.strip()
    logger.info(f"Groq used {response.usage.total_tokens} tokens (model: {GROQ_MODEL})")
    return _parse_message(raw, channel)


# ── Anthropic ─────────────────────────────────────────────────────────────────

def generate_with_claude(lead: dict, channel: str) -> dict:
    """Generate message using Anthropic Claude."""
    try:
        import anthropic
    except ImportError:
        logger.error("anthropic package not installed. Run: pip install anthropic")
        return {"subject": "", "body": ""}

    client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)
    prompt = _build_prompt(lead, channel)

    response = client.messages.create(
        model="claude-sonnet-4-20250514",
        max_tokens=400,
        system=SYSTEM_PROMPT,
        messages=[{"role": "user", "content": prompt}],
    )
    raw = response.content[0].text.strip()
    return _parse_message(raw, channel)


# ── OpenAI ────────────────────────────────────────────────────────────────────

def generate_with_openai(lead: dict, channel: str) -> dict:
    """Generate message using OpenAI GPT-3.5-turbo."""
    try:
        from openai import OpenAI
    except ImportError:
        logger.error("openai package not installed. Run: pip install openai")
        return {"subject": "", "body": ""}

    client = OpenAI(api_key=OPENAI_API_KEY)
    prompt = _build_prompt(lead, channel)

    response = client.chat.completions.create(
        model="gpt-3.5-turbo",
        max_tokens=400,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user",   "content": prompt},
        ],
    )
    raw = response.choices[0].message.content.strip()
    return _parse_message(raw, channel)


# ── Shared helpers ────────────────────────────────────────────────────────────

def _parse_message(raw: str, channel: str) -> dict:
    """Split out subject line (for email) from body."""
    subject = ""
    body = raw

    if channel == "email" and raw.lower().startswith("subject:"):
        lines = raw.split("\n", 1)
        subject = lines[0].replace("Subject:", "").replace("subject:", "").strip()
        body = lines[1].strip() if len(lines) > 1 else ""

    return {"subject": subject, "body": body}


def generate_message(lead: dict, channel: str = "email") -> dict:
    """
    Main entry point. Picks provider based on LLM_PROVIDER in .env

    Returns: {"subject": str, "body": str}
    """
    name = lead.get("full_name") or lead.get("first_name", "unknown")
    logger.info(f"Generating {channel} message for: {name} (provider: {LLM_PROVIDER})")

    try:
        if LLM_PROVIDER == "groq":
            result = generate_with_groq(lead, channel)
        elif LLM_PROVIDER == "anthropic":
            result = generate_with_claude(lead, channel)
        else:
            result = generate_with_openai(lead, channel)

        logger.info(f"Message generated for {name} ({channel})")
        return result

    except Exception as e:
        logger.error(f"Message generation failed for {name}: {e}")
        return _fallback_template(lead, channel)


def _fallback_template(lead: dict, channel: str) -> dict:
    """Basic template if AI call fails."""
    name    = lead.get("first_name") or "there"
    company = lead.get("company", "your company")
    title   = lead.get("job_title", "")

    body = (
        f"Hi {name},\n\n"
        f"I came across your profile and noticed you're the {title} at {company}. "
        f"I'd love to share how {YOUR_PRODUCT} could be valuable for your team.\n\n"
        f"Would you be open to a quick 15-minute chat this week?\n\n"
        f"Best,\n{YOUR_NAME}\n{YOUR_COMPANY}"
    )
    subject = f"Quick question for you, {name}"
    return {"subject": subject, "body": body}
