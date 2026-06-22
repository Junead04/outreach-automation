"""
stage3_outreach/whatsapp_sender.py
====================================
Sends WhatsApp messages via Meta's WhatsApp Cloud API (free tier).

Free tier: 1,000 conversations/month.

Setup:
  1. Go to https://developers.facebook.com/
  2. Create an App > Add WhatsApp product
  3. Get your Phone Number ID and Temporary Access Token
  4. Paste them in config/settings.py

Note: Recipients must have opted in, or you must use pre-approved template messages.
      The free tier requires using approved message templates initially.
"""

import requests
import time
from utils.logger import get_logger
from config.settings import WHATSAPP_TOKEN, WHATSAPP_PHONE_ID, SEND_DELAY_SECONDS

logger = get_logger("whatsapp_sender")

WHATSAPP_API_URL = f"https://graph.facebook.com/v18.0/{WHATSAPP_PHONE_ID}/messages"


def send_whatsapp(phone_number: str, message: str) -> bool:
    """
    Send a free-form WhatsApp text message.

    Args:
        phone_number: Recipient's phone in international format, e.g. "+919876543210"
        message:      Plain text message body (under 4096 chars)

    Returns:
        True if sent successfully, False otherwise

    Important:
        Free-form messages can only be sent within a 24-hour window after the
        recipient last messaged you. For cold outreach, use send_template() instead.
    """
    if not WHATSAPP_TOKEN or WHATSAPP_TOKEN == "YOUR_WHATSAPP_TOKEN":
        logger.warning("WhatsApp credentials not configured — skipping")
        return False

    if not phone_number:
        logger.warning("No phone number provided — skipping WhatsApp send")
        return False

    # Normalise phone number
    phone_number = phone_number.replace(" ", "").replace("-", "")
    if not phone_number.startswith("+"):
        phone_number = "+" + phone_number

    payload = {
        "messaging_product": "whatsapp",
        "recipient_type": "individual",
        "to": phone_number,
        "type": "text",
        "text": {"preview_url": False, "body": message},
    }

    headers = {
        "Authorization": f"Bearer {WHATSAPP_TOKEN}",
        "Content-Type": "application/json",
    }

    try:
        resp = requests.post(WHATSAPP_API_URL, json=payload, headers=headers, timeout=15)
        if resp.status_code == 200:
            msg_id = resp.json().get("messages", [{}])[0].get("id", "?")
            logger.info(f"WhatsApp sent to {phone_number} — message_id: {msg_id}")
            time.sleep(SEND_DELAY_SECONDS)
            return True
        else:
            logger.error(f"WhatsApp API error {resp.status_code}: {resp.text[:300]}")
    except requests.RequestException as e:
        logger.error(f"WhatsApp request failed for {phone_number}: {e}")

    return False


def send_template(phone_number: str, template_name: str, language: str = "en_US",
                  components: list = None) -> bool:
    """
    Send a pre-approved WhatsApp template message (works for cold outreach).

    You must create and get your template approved in the Meta Business Manager first.
    Template example name: "outreach_intro"

    Args:
        phone_number:  Recipient's number in international format
        template_name: Your approved template name (e.g. "outreach_intro")
        language:      Language code (default "en_US")
        components:    List of component dicts to fill template variables

    Returns:
        True if sent, False otherwise
    """
    if not WHATSAPP_TOKEN or WHATSAPP_TOKEN == "YOUR_WHATSAPP_TOKEN":
        logger.warning("WhatsApp credentials not configured — skipping")
        return False

    if not phone_number:
        return False

    phone_number = phone_number.replace(" ", "").replace("-", "")
    if not phone_number.startswith("+"):
        phone_number = "+" + phone_number

    payload = {
        "messaging_product": "whatsapp",
        "to": phone_number,
        "type": "template",
        "template": {
            "name": template_name,
            "language": {"code": language},
            "components": components or [],
        },
    }

    headers = {
        "Authorization": f"Bearer {WHATSAPP_TOKEN}",
        "Content-Type": "application/json",
    }

    try:
        resp = requests.post(WHATSAPP_API_URL, json=payload, headers=headers, timeout=15)
        if resp.status_code == 200:
            logger.info(f"WhatsApp template '{template_name}' sent to {phone_number}")
            time.sleep(SEND_DELAY_SECONDS)
            return True
        else:
            logger.error(f"WhatsApp template error {resp.status_code}: {resp.text[:300]}")
    except requests.RequestException as e:
        logger.error(f"WhatsApp template request failed: {e}")

    return False

import urllib.parse

def generate_whatsapp_link(phone_number: str, message: str) -> str:
    """
    Generate a click-to-chat WhatsApp link.
    No API key needed — opens WhatsApp with message pre-filled.
    User clicks Send manually.
    """
    if not phone_number:
        return ""
    # Clean phone number — keep only digits
    clean_phone = "".join(c for c in phone_number if c.isdigit())
    encoded_msg = urllib.parse.quote(message)
    return f"https://wa.me/{clean_phone}?text={encoded_msg}"