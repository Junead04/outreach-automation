"""
tracking/tracker.py
====================
Tracking module — works with BOTH SQLite (local) and Postgres (cloud).
Uses the same get_connection() / USE_POSTGRES detection as utils/database.py.
"""

from utils.database import get_connection, _q, _now_func, USE_POSTGRES
from utils.logger import get_logger

logger = get_logger("tracker")


def init_tracking_db():
    """Tracking columns are already created in utils.database.init_db()."""
    pass


def mark_opened(msg_id: int):
    conn = get_connection()
    c = conn.cursor()
    if USE_POSTGRES:
        c.execute("""
            UPDATE messages
            SET opened_at = COALESCE(opened_at, NOW()::text),
                open_count = COALESCE(open_count, 0) + 1
            WHERE id = %s
        """, (msg_id,))
    else:
        c.execute("""
            UPDATE messages
            SET opened_at = COALESCE(opened_at, datetime('now')),
                open_count = COALESCE(open_count, 0) + 1
            WHERE id = ?
        """, (msg_id,))
    conn.commit()
    conn.close()
    logger.info(f"Marked opened: msg #{msg_id}")


def mark_replied(msg_id: int, reply_text: str = ""):
    conn = get_connection()
    c = conn.cursor()
    if USE_POSTGRES:
        c.execute("""
            UPDATE messages SET replied_at = NOW()::text, reply_text = %s WHERE id = %s
        """, (reply_text, msg_id))
    else:
        c.execute("""
            UPDATE messages SET replied_at = datetime('now'), reply_text = ? WHERE id = ?
        """, (reply_text, msg_id))
    conn.commit()
    conn.close()
    logger.info(f"Marked replied: msg #{msg_id}")


def mark_delivered(msg_id: int):
    conn = get_connection()
    c = conn.cursor()
    if USE_POSTGRES:
        c.execute("""
            UPDATE messages SET delivered_at = NOW()::text, status='sent' WHERE id = %s
        """, (msg_id,))
    else:
        c.execute("""
            UPDATE messages SET delivered_at = datetime('now'), status='sent' WHERE id = ?
        """, (msg_id,))
    conn.commit()
    conn.close()


def get_channel_stats(channel=None):
    conn = get_connection()
    c = conn.cursor()

    if channel:
        c.execute(_q("SELECT COUNT(*) AS n FROM messages WHERE channel = ?"), (channel,))
        total = c.fetchone()["n"]
        c.execute(_q("SELECT COUNT(*) AS n FROM messages WHERE channel = ? AND status='sent'"), (channel,))
        sent = c.fetchone()["n"]
        c.execute(_q("SELECT COUNT(*) AS n FROM messages WHERE channel = ? AND opened_at IS NOT NULL"), (channel,))
        opened = c.fetchone()["n"]
        c.execute(_q("SELECT COUNT(*) AS n FROM messages WHERE channel = ? AND replied_at IS NOT NULL"), (channel,))
        replied = c.fetchone()["n"]
        c.execute(_q("SELECT COUNT(*) AS n FROM messages WHERE channel = ? AND status='failed'"), (channel,))
        failed = c.fetchone()["n"]
    else:
        c.execute("SELECT COUNT(*) AS n FROM messages")
        total = c.fetchone()["n"]
        c.execute(_q("SELECT COUNT(*) AS n FROM messages WHERE status='sent'"))
        sent = c.fetchone()["n"]
        c.execute(_q("SELECT COUNT(*) AS n FROM messages WHERE opened_at IS NOT NULL"))
        opened = c.fetchone()["n"]
        c.execute(_q("SELECT COUNT(*) AS n FROM messages WHERE replied_at IS NOT NULL"))
        replied = c.fetchone()["n"]
        c.execute(_q("SELECT COUNT(*) AS n FROM messages WHERE status='failed'"))
        failed = c.fetchone()["n"]

    conn.close()
    return {
        "total": total, "sent": sent, "opened": opened,
        "replied": replied, "failed": failed,
        "open_rate":  round(opened  / sent * 100, 1) if sent  else 0,
        "reply_rate": round(replied / sent * 100, 1) if sent  else 0,
        "fail_rate":  round(failed  / total* 100, 1) if total else 0,
    }


def get_channel_history(channel=None, status=None, search=None, limit=200):
    conn = get_connection()
    c = conn.cursor()
    q = """
        SELECT m.*, l.full_name, l.email, l.phone, l.company, l.job_title, l.linkedin_url
        FROM messages m JOIN leads l ON m.lead_id = l.id WHERE 1=1
    """
    params = []
    if channel:
        q += " AND m.channel = ?"; params.append(channel)
    if status:
        q += " AND m.status = ?"; params.append(status)
    if search:
        like = f"%{search}%"
        q += " AND (l.full_name LIKE ? OR l.company LIKE ? OR m.subject LIKE ?)"
        params += [like, like, like]
    q += " ORDER BY m.generated_at DESC LIMIT ?"
    params.append(limit)

    c.execute(_q(q), tuple(params))
    rows = c.fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_daily_stats(days=30):
    conn = get_connection()
    c = conn.cursor()
    if USE_POSTGRES:
        c.execute("""
            SELECT TO_CHAR(generated_at::timestamp, 'YYYY-MM-DD') as date,
                   COUNT(*) as total,
                   SUM(CASE WHEN status='sent' THEN 1 ELSE 0 END) as sent,
                   SUM(CASE WHEN opened_at IS NOT NULL THEN 1 ELSE 0 END) as opened,
                   SUM(CASE WHEN replied_at IS NOT NULL THEN 1 ELSE 0 END) as replied
            FROM messages
            WHERE generated_at::timestamp >= NOW() - (%s || ' days')::interval
            GROUP BY date ORDER BY date ASC
        """, (days,))
    else:
        c.execute("""
            SELECT DATE(generated_at) as date,
                   COUNT(*) as total,
                   SUM(CASE WHEN status='sent' THEN 1 ELSE 0 END) as sent,
                   SUM(CASE WHEN opened_at IS NOT NULL THEN 1 ELSE 0 END) as opened,
                   SUM(CASE WHEN replied_at IS NOT NULL THEN 1 ELSE 0 END) as replied
            FROM messages
            WHERE generated_at >= DATE('now', ?)
            GROUP BY DATE(generated_at) ORDER BY date ASC
        """, (f"-{days} days",))
    rows = c.fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_funnel_stats():
    from utils.database import get_stats
    overall  = get_channel_stats()
    pipeline = get_stats()
    return {
        "scraped":  pipeline["total"],
        "enriched": pipeline["enriched"],
        "messaged": overall["total"],
        "sent":     overall["sent"],
        "opened":   overall["opened"],
        "replied":  overall["replied"],
    }
