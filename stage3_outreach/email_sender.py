"""
stage3_outreach/email_sender.py
Sends emails via Gmail SMTP with tracking pixel.
"""
import os
import smtplib
import time
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from utils.logger import get_logger
from config.settings import GMAIL_ADDRESS, GMAIL_APP_PASSWORD, SEND_DELAY_SECONDS

logger = get_logger("email_sender")


def get_pixel_html(msg_id: int) -> str:
    """Get tracking pixel HTML — reads public URL from file."""
    try:
        # Try multiple possible paths for public_url.txt
        possible_paths = [
            "tracking/public_url.txt",
            os.path.join(os.path.dirname(__file__), "..", "tracking", "public_url.txt"),
        ]
        for path in possible_paths:
            path = os.path.normpath(path)
            if os.path.exists(path):
                with open(path, "r") as f:
                    url = f.read().strip()
                if url:
                    pixel_url = f"{url}/track/open/{msg_id}"
                    logger.info(f"Pixel URL: {pixel_url}")
                    return f'<img src="{pixel_url}" width="1" height="1" style="display:none;visibility:hidden" alt="" />'
        logger.warning("public_url.txt not found — no tracking pixel")
    except Exception as e:
        logger.error(f"Pixel error: {e}")
    return ""


def send_email(to_address: str, subject: str, body: str, msg_id: int = None) -> bool:
    """Send email with tracking pixel embedded."""
    if not GMAIL_ADDRESS or GMAIL_ADDRESS == "your@gmail.com":
        logger.warning("Gmail not configured"); return False
    if not to_address:
        logger.warning("No recipient"); return False

    try:
        msg = MIMEMultipart("alternative")
        msg["From"]    = GMAIL_ADDRESS
        msg["To"]      = to_address
        msg["Subject"] = subject

        # Plain text
        msg.attach(MIMEText(body, "plain"))

        # HTML with tracking pixel
        html_body = (
            body
            .replace("&", "&amp;")
            .replace("<", "&lt;")
            .replace(">", "&gt;")
            .replace("\n", "<br>")
        )

        # Get pixel
        pixel_html = ""
        if msg_id:
            pixel_html = get_pixel_html(msg_id)
            if pixel_html:
                logger.info(f"Tracking pixel embedded for msg #{msg_id}")
            else:
                logger.warning(f"No pixel for msg #{msg_id}")

        html = f"""<html>
<body style="font-family:Arial,sans-serif;font-size:14px;line-height:1.7;color:#333;max-width:580px;margin:0 auto;padding:24px">
<p>{html_body}</p>
{pixel_html}
</body>
</html>"""

        msg.attach(MIMEText(html, "html"))

        with smtplib.SMTP_SSL("smtp.gmail.com", 465) as s:
            s.login(GMAIL_ADDRESS, GMAIL_APP_PASSWORD)
            s.sendmail(GMAIL_ADDRESS, to_address, msg.as_string())

        logger.info(
            f"Email sent to {to_address} — '{subject}'"
            + (f" [tracking #{msg_id}]" if msg_id else "")
        )
        time.sleep(SEND_DELAY_SECONDS)
        return True

    except smtplib.SMTPAuthenticationError:
        logger.error("Gmail auth failed. Check credentials.")
    except Exception as e:
        logger.error(f"Email error: {e}")
    return False