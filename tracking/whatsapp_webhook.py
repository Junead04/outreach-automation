"""
tracking/whatsapp_webhook.py
==============================
Handles WhatsApp webhooks from Meta Cloud API.
Automatically tracks:
  - Message delivered (delivery receipt)
  - Message read (read receipt)
  - Reply received

Meta sends webhooks to your public URL when any of these events happen.
"""

import os
import sys
import sqlite3
import json

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from utils.logger import get_logger
from config.settings import DATABASE_PATH

logger = get_logger("whatsapp_webhook")

# Your WhatsApp webhook verify token — set this in .env
WEBHOOK_VERIFY_TOKEN = os.getenv("WHATSAPP_WEBHOOK_TOKEN", "outreach_webhook_token_123")


def get_connection():
    conn = sqlite3.connect(DATABASE_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def find_message_by_phone(phone: str) -> dict | None:
    """Find the most recent sent WhatsApp message for a phone number."""
    # Normalise phone
    phone_clean = phone.replace("+", "").replace(" ", "").replace("-", "")

    conn = get_connection()
    row = conn.execute("""
        SELECT m.id, m.status, m.body
        FROM messages m
        JOIN leads l ON m.lead_id = l.id
        WHERE m.channel = 'whatsapp'
        AND m.status = 'sent'
        AND (
            REPLACE(REPLACE(l.phone, '+', ''), ' ', '') = ?
            OR REPLACE(REPLACE(l.phone, '+', ''), ' ', '') LIKE ?
        )
        ORDER BY m.sent_at DESC
        LIMIT 1
    """, (phone_clean, f"%{phone_clean[-10:]}")).fetchone()
    conn.close()
    return dict(row) if row else None


def handle_delivery(phone: str, wa_message_id: str):
    """Mark WhatsApp message as delivered."""
    msg = find_message_by_phone(phone)
    if msg:
        conn = get_connection()
        conn.execute("""
            UPDATE messages SET delivered_at = datetime('now')
            WHERE id = ?
        """, (msg["id"],))
        conn.commit()
        conn.close()
        logger.info(f"WhatsApp delivered to {phone} (msg #{msg['id']})")


def handle_read(phone: str, wa_message_id: str):
    """Mark WhatsApp message as read (opened)."""
    msg = find_message_by_phone(phone)
    if msg:
        conn = get_connection()
        conn.execute("""
            UPDATE messages
            SET opened_at  = COALESCE(opened_at, datetime('now')),
                open_count = COALESCE(open_count, 0) + 1
            WHERE id = ?
        """, (msg["id"],))
        conn.commit()
        conn.close()
        logger.info(f"WhatsApp read by {phone} (msg #{msg['id']})")


def handle_reply(phone: str, reply_text: str):
    """Mark WhatsApp message as replied."""
    msg = find_message_by_phone(phone)
    if msg:
        conn = get_connection()
        conn.execute("""
            UPDATE messages
            SET replied_at = datetime('now'),
                reply_text = ?
            WHERE id = ?
        """, (f"WhatsApp reply: {reply_text[:500]}", msg["id"]))
        conn.commit()
        conn.close()
        logger.info(f"WhatsApp reply from {phone}: {reply_text[:100]}")


def process_webhook_payload(payload: dict):
    """
    Process incoming Meta WhatsApp webhook payload.
    Handles: delivered, read, and incoming reply messages.
    """
    try:
        entry = payload.get("entry", [])
        for e in entry:
            changes = e.get("changes", [])
            for change in changes:
                value = change.get("value", {})

                # ── Delivery & read status updates ─────────────────────────
                statuses = value.get("statuses", [])
                for status in statuses:
                    phone      = status.get("recipient_id", "")
                    msg_status = status.get("status", "")
                    msg_id     = status.get("id", "")

                    if msg_status == "delivered":
                        handle_delivery(phone, msg_id)
                    elif msg_status == "read":
                        handle_read(phone, msg_id)

                # ── Incoming reply messages ─────────────────────────────────
                messages = value.get("messages", [])
                for msg in messages:
                    if msg.get("type") == "text":
                        phone       = msg.get("from", "")
                        reply_text  = msg.get("text", {}).get("body", "")
                        handle_reply(phone, reply_text)

    except Exception as e:
        logger.error(f"Webhook processing error: {e}")
