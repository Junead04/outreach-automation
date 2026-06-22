"""
tracking/tracking_server.py
=============================
Tracking server that handles:
1. Email open pixel (auto marks email as opened)
2. WhatsApp webhooks (auto marks delivered/read/replied)
3. Gmail reply poller (auto marks email as replied)
4. ngrok tunnel (makes localhost public)

Run: python tracking/tracking_server.py
"""

import os, sys, json, threading, time, sqlite3
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from flask import Flask, request, Response, jsonify
from utils.logger import get_logger

logger = get_logger("tracking_server")
app    = Flask(__name__)

# 1x1 transparent GIF
PIXEL = (
    b"\x47\x49\x46\x38\x39\x61\x01\x00\x01\x00\x80\x00\x00"
    b"\xff\xff\xff\x00\x00\x00\x21\xf9\x04\x00\x00\x00\x00"
    b"\x00\x2c\x00\x00\x00\x00\x01\x00\x01\x00\x00\x02\x02"
    b"\x44\x01\x00\x3b"
)

PUBLIC_URL           = ""
WEBHOOK_VERIFY_TOKEN = os.getenv("WHATSAPP_WEBHOOK_TOKEN", "outreach_webhook_token_123")


# ── Save/get public URL ───────────────────────────────────────────────────────
def save_public_url(url):
    os.makedirs("tracking", exist_ok=True)
    with open("tracking/public_url.txt", "w") as f:
        f.write(url)
    logger.info(f"Public URL saved: {url}")


def get_public_url():
    try:
        with open("tracking/public_url.txt") as f:
            return f.read().strip()
    except Exception:
        return ""


# ── Email open pixel ──────────────────────────────────────────────────────────
@app.route("/track/open/<int:msg_id>")
def track_open(msg_id):
    """Called when Gmail loads the tracking pixel — auto marks as opened."""
    try:
        from tracking.tracker import mark_opened
        mark_opened(msg_id)
        logger.info(f"AUTO: Email opened — msg #{msg_id}")
    except Exception as e:
        logger.error(f"Pixel error: {e}")
    return Response(PIXEL, mimetype="image/gif",
                    headers={"Cache-Control":"no-cache,no-store"})


# ── WhatsApp webhook ──────────────────────────────────────────────────────────
@app.route("/webhook/whatsapp", methods=["GET"])
def whatsapp_verify():
    """Meta verification handshake."""
    mode      = request.args.get("hub.mode")
    token     = request.args.get("hub.verify_token")
    challenge = request.args.get("hub.challenge")
    if mode == "subscribe" and token == WEBHOOK_VERIFY_TOKEN:
        logger.info("WhatsApp webhook verified!")
        return challenge, 200
    return "Forbidden", 403


@app.route("/webhook/whatsapp", methods=["POST"])
def whatsapp_webhook():
    """Receives WhatsApp delivery, read, reply events — auto updates DB."""
    try:
        payload = request.get_json()
        if payload:
            process_whatsapp_payload(payload)
        return jsonify({"status": "ok"}), 200
    except Exception as e:
        logger.error(f"WhatsApp webhook error: {e}")
        return jsonify({"error": str(e)}), 500


def process_whatsapp_payload(payload):
    """Process Meta WhatsApp webhook events."""
    from dotenv import load_dotenv
    load_dotenv(override=True)
    db_path = os.getenv("DATABASE_PATH", "database/leads.db")

    try:
        for entry in payload.get("entry", []):
            for change in entry.get("changes", []):
                value = change.get("value", {})

                # Delivery and read status
                for status in value.get("statuses", []):
                    phone      = status.get("recipient_id", "")
                    msg_status = status.get("status", "")

                    conn = sqlite3.connect(db_path)
                    conn.row_factory = sqlite3.Row

                    # Find message by phone
                    phone_clean = phone.replace("+","").replace(" ","")
                    msg = conn.execute("""
                        SELECT m.id FROM messages m
                        JOIN leads l ON m.lead_id = l.id
                        WHERE m.channel='whatsapp' AND m.status='sent'
                        AND REPLACE(REPLACE(l.phone,'+',''),' ','') LIKE ?
                        ORDER BY m.sent_at DESC LIMIT 1
                    """, (f"%{phone_clean[-10:]}",)).fetchone()

                    if msg:
                        if msg_status == "delivered":
                            conn.execute("UPDATE messages SET delivered_at=datetime('now') WHERE id=?",
                                         (msg["id"],))
                            logger.info(f"AUTO: WhatsApp delivered to {phone}")
                        elif msg_status == "read":
                            conn.execute("""UPDATE messages SET
                                opened_at=COALESCE(opened_at,datetime('now')),
                                open_count=COALESCE(open_count,0)+1
                                WHERE id=?""", (msg["id"],))
                            logger.info(f"AUTO: WhatsApp read by {phone}")
                        conn.commit()
                    conn.close()

                # Incoming reply messages
                for msg in value.get("messages", []):
                    if msg.get("type") == "text":
                        phone      = msg.get("from","")
                        reply_text = msg.get("text",{}).get("body","")

                        conn = sqlite3.connect(db_path)
                        conn.row_factory = sqlite3.Row
                        phone_clean = phone.replace("+","").replace(" ","")
                        row = conn.execute("""
                            SELECT m.id FROM messages m
                            JOIN leads l ON m.lead_id = l.id
                            WHERE m.channel='whatsapp'
                            AND REPLACE(REPLACE(l.phone,'+',''),' ','') LIKE ?
                            ORDER BY m.sent_at DESC LIMIT 1
                        """, (f"%{phone_clean[-10:]}",)).fetchone()

                        if row:
                            conn.execute("""UPDATE messages SET
                                replied_at=datetime('now'),
                                reply_text=?
                                WHERE id=?""",
                                (f"WhatsApp: {reply_text[:500]}", row["id"]))
                            conn.commit()
                            logger.info(f"AUTO: WhatsApp reply from {phone}: {reply_text[:50]}")
                        conn.close()
    except Exception as e:
        logger.error(f"WhatsApp payload error: {e}")


# ── Gmail reply poller ────────────────────────────────────────────────────────
def gmail_poll_loop():
    """Check Gmail inbox every 5 minutes for replies."""
    import base64
    logger.info("Gmail reply poller started — checks every 5 minutes")

    while True:
        try:
            from tracking.gmail_auth import get_gmail_service
            from dotenv import load_dotenv
            load_dotenv(override=True)
            db_path = os.getenv("DATABASE_PATH", "database/leads.db")

            service = get_gmail_service()
            if not service:
                time.sleep(300); continue

            # Get sent messages that haven't been replied to
            conn = sqlite3.connect(db_path)
            conn.row_factory = sqlite3.Row
            sent_msgs = conn.execute("""
                SELECT m.id, m.subject, l.email, l.full_name
                FROM messages m JOIN leads l ON m.lead_id = l.id
                WHERE m.channel='email' AND m.status='sent'
                AND m.replied_at IS NULL AND l.email IS NOT NULL
            """).fetchall()
            conn.close()

            if not sent_msgs:
                time.sleep(300); continue

            logger.info(f"Checking replies for {len(sent_msgs)} sent emails...")

            # Search Gmail inbox for recent emails
            results = service.users().messages().list(
                userId="me", q="in:inbox newer_than:7d", maxResults=50
            ).execute()

            for inbox_msg in results.get("messages", []):
                detail = service.users().messages().get(
                    userId="me", id=inbox_msg["id"], format="full"
                ).execute()

                headers = {
                    h["name"].lower(): h["value"]
                    for h in detail["payload"].get("headers", [])
                }
                subject  = headers.get("subject", "")
                from_addr= headers.get("from", "")

                # Get email body
                body = ""
                payload = detail["payload"]
                if "parts" in payload:
                    for part in payload["parts"]:
                        if part["mimeType"] == "text/plain":
                            data = part["body"].get("data","")
                            if data:
                                body = base64.urlsafe_b64decode(data).decode("utf-8","ignore")[:500]
                                break
                else:
                    data = payload["body"].get("data","")
                    if data:
                        body = base64.urlsafe_b64decode(data).decode("utf-8","ignore")[:500]

                # Match reply to sent message
                for sent in sent_msgs:
                    sent_subj  = sent["subject"] or ""
                    lead_email = sent["email"]   or ""

                    your_email = os.getenv("GMAIL_ADDRESS", "").lower().strip()
                    is_reply = (
                        "re:" in subject.lower() and
                        sent_subj.lower() in subject.lower() and
                        your_email not in from_addr.lower()
                    )

                    if is_reply:
                        conn = sqlite3.connect(db_path)
                        conn.execute("""
                            UPDATE messages SET
                                replied_at = datetime('now'),
                                reply_text = ?
                            WHERE id = ?
                        """, (f"From {from_addr}: {body}", sent["id"]))
                        conn.commit()
                        conn.close()
                        logger.info(f"AUTO: Email reply detected from {from_addr}")

        except Exception as e:
            logger.error(f"Gmail poll error: {e}")

        time.sleep(300)  # wait 5 minutes


# ── ngrok ─────────────────────────────────────────────────────────────────────
def start_ngrok(port=5001):
    try:
        from pyngrok import ngrok, conf
        token = os.getenv("NGROK_AUTH_TOKEN","")
        if token:
            conf.get_default().auth_token = token
        tunnel    = ngrok.connect(port, "http")
        public_url= tunnel.public_url
        logger.info(f"ngrok tunnel: {public_url}")
        return public_url
    except Exception as e:
        logger.error(f"ngrok error: {e}")
        return f"http://localhost:{port}"


# ── Health check ──────────────────────────────────────────────────────────────
@app.route("/health")
def health():
    return jsonify({"status":"running","public_url": get_public_url()})


# ── Main ──────────────────────────────────────────────────────────────────────
def main():
    global PUBLIC_URL
    port = 5001

    print("\n" + "="*60)
    print("  OUTREACH TRACKING SERVER")
    print("="*60)

    # Start ngrok
    print("\n  Starting ngrok tunnel...")
    PUBLIC_URL = start_ngrok(port)
    save_public_url(PUBLIC_URL)

    print(f"\n  ✅ Public URL: {PUBLIC_URL}")
    print(f"\n  Email pixel:      {PUBLIC_URL}/track/open/<msg_id>")
    print(f"  WhatsApp webhook: {PUBLIC_URL}/webhook/whatsapp")
    print(f"\n  WhatsApp webhook settings:")
    print(f"  Callback URL: {PUBLIC_URL}/webhook/whatsapp")
    print(f"  Verify token: {WEBHOOK_VERIFY_TOKEN}")

    # Start Gmail poller in background thread
    try:
        if os.path.exists("tracking/token.json"):
            t = threading.Thread(target=gmail_poll_loop, daemon=True)
            t.start()
            print("\n  ✅ Gmail reply poller started (every 5 mins)")
        else:
            print("\n  ⚠️  Gmail poller not started")
            print("     Run: python tracking/gmail_auth.py first")
    except Exception as e:
        print(f"\n  ⚠️  Gmail poller error: {e}")

    print("\n" + "="*60)
    print("  Keep this window open while testing!")
    print("="*60 + "\n")

    app.run(host="0.0.0.0", port=port, debug=False)


if __name__ == "__main__":
    main()
