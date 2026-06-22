"""
tracking/gmail_poller.py
==========================
Automatically checks Gmail inbox every 5 minutes for replies.
When a reply is detected, updates the database automatically.

Run in background:
    python tracking/gmail_poller.py
"""

import os
import sys
import time
import base64
import sqlite3
import threading
from datetime import datetime

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from utils.logger import get_logger
from config.settings import DATABASE_PATH

logger = get_logger("gmail_poller")

POLL_INTERVAL = 300  # check every 5 minutes


def get_connection():
    conn = sqlite3.connect(DATABASE_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def get_sent_messages():
    """Get all sent email messages that haven't been replied to yet."""
    conn = get_connection()
    rows = conn.execute("""
        SELECT m.id, m.subject, m.sent_at, l.email, l.full_name
        FROM messages m
        JOIN leads l ON m.lead_id = l.id
        WHERE m.channel = 'email'
        AND m.status = 'sent'
        AND m.replied_at IS NULL
        AND l.email IS NOT NULL
        AND m.sent_at IS NOT NULL
    """).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def mark_reply_in_db(msg_id: int, reply_text: str, sender_email: str):
    """Mark a message as replied in the database."""
    conn = get_connection()
    conn.execute("""
        UPDATE messages
        SET replied_at = datetime('now'),
            reply_text = ?
        WHERE id = ?
    """, (f"From {sender_email}: {reply_text[:500]}", msg_id))
    conn.commit()
    conn.close()
    logger.info(f"Auto-marked reply for message #{msg_id} from {sender_email}")


def mark_opened_in_db(msg_id: int):
    """Mark a message as opened."""
    conn = get_connection()
    conn.execute("""
        UPDATE messages
        SET opened_at = COALESCE(opened_at, datetime('now')),
            open_count = COALESCE(open_count, 0) + 1
        WHERE id = ?
    """, (msg_id,))
    conn.commit()
    conn.close()


def decode_email_body(payload):
    """Decode email body from Gmail API response."""
    body = ""
    if "parts" in payload:
        for part in payload["parts"]:
            if part["mimeType"] == "text/plain":
                data = part["body"].get("data", "")
                if data:
                    body = base64.urlsafe_b64decode(data).decode("utf-8", errors="ignore")
                    break
    else:
        data = payload["body"].get("data", "")
        if data:
            body = base64.urlsafe_b64decode(data).decode("utf-8", errors="ignore")
    return body[:1000]


def check_for_replies():
    """Check Gmail inbox for replies to our sent messages."""
    try:
        from tracking.gmail_auth import get_gmail_service
        service = get_gmail_service()
        if not service:
            logger.warning("Gmail service not available — skipping reply check")
            return

        sent_messages = get_sent_messages()
        if not sent_messages:
            logger.debug("No sent messages to check for replies")
            return

        logger.info(f"Checking replies for {len(sent_messages)} sent messages...")

        # Search Gmail inbox for replies
        # Look for emails received in the last 7 days
        results = service.users().messages().list(
            userId="me",
            q="in:inbox newer_than:7d",
            maxResults=50,
        ).execute()

        inbox_messages = results.get("messages", [])
        if not inbox_messages:
            logger.debug("No inbox messages found")
            return

        # Get details of each inbox message
        for inbox_msg in inbox_messages:
            msg_detail = service.users().messages().get(
                userId="me",
                id=inbox_msg["id"],
                format="full",
            ).execute()

            headers = {
                h["name"].lower(): h["value"]
                for h in msg_detail["payload"].get("headers", [])
            }

            from_addr = headers.get("from", "")
            subject   = headers.get("subject", "")
            in_reply_to = headers.get("in-reply-to", "")
            references  = headers.get("references", "")

            # Check if this inbox message is a reply to one of our sent messages
            for sent_msg in sent_messages:
                sent_subject = sent_msg.get("subject", "")
                lead_email   = sent_msg.get("email", "")

                # Match by: subject line contains Re: + our subject
                # OR the from address matches the lead's email
                is_reply = (
                    (f"re: {sent_subject.lower()}" in subject.lower()) or
                    (sent_subject.lower() in subject.lower() and "re:" in subject.lower()) or
                    (lead_email and lead_email.lower() in from_addr.lower() and sent_subject.lower() in subject.lower())
                )

                if is_reply:
                    body = decode_email_body(msg_detail["payload"])
                    mark_reply_in_db(sent_msg["id"], body, from_addr)
                    logger.info(f"Reply detected from {from_addr} for message #{sent_msg['id']}")

    except Exception as e:
        logger.error(f"Gmail reply check failed: {e}")


def poll_loop():
    """Run the polling loop continuously."""
    logger.info("Gmail reply poller started. Checking every 5 minutes...")
    while True:
        try:
            check_for_replies()
        except Exception as e:
            logger.error(f"Polling error: {e}")
        time.sleep(POLL_INTERVAL)


def start_poller_thread():
    """Start the poller in a background thread."""
    t = threading.Thread(target=poll_loop, daemon=True)
    t.start()
    logger.info("Gmail poller running in background thread")
    return t


if __name__ == "__main__":
    # Run once immediately then loop
    logger.info("Starting Gmail reply poller...")
    check_for_replies()
    poll_loop()
