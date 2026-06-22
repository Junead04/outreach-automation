"""
utils/database.py
==================
Database layer that works BOTH locally (SQLite) and on Streamlit Cloud (Postgres).

How it decides which to use:
  - If DATABASE_URL is set (a Postgres connection string) -> uses Postgres
  - Otherwise -> uses local SQLite file (DATABASE_PATH)

This means the SAME code works on your laptop and on Streamlit Cloud.
No changes needed anywhere else in the project.
"""

import os


def _get_database_url():
    """Read DATABASE_URL from env/Streamlit secrets, if present."""
    url = os.getenv("DATABASE_URL", "")
    if not url:
        try:
            import streamlit as st
            url = st.secrets.get("DATABASE_URL", "")
        except Exception:
            pass
    return url


USE_POSTGRES = bool(_get_database_url())


# ─────────────────────────────────────────────────────────────────────────────
# CONNECTION HELPERS
# ─────────────────────────────────────────────────────────────────────────────

def get_connection():
    """Returns a DB connection — Postgres if DATABASE_URL is set, else SQLite."""
    if USE_POSTGRES:
        import psycopg2
        import psycopg2.extras
        url = _get_database_url()
        conn = psycopg2.connect(url, cursor_factory=psycopg2.extras.RealDictCursor)
        return conn
    else:
        import sqlite3
        from config.settings import DATABASE_PATH
        os.makedirs(os.path.dirname(DATABASE_PATH) or ".", exist_ok=True)
        conn = sqlite3.connect(DATABASE_PATH)
        conn.row_factory = sqlite3.Row
        return conn


def _q(query: str) -> str:
    """
    Convert a SQLite-style query (using ?) to Postgres-style (%s) when needed.
    Lets the rest of the code keep writing '?' placeholders everywhere.
    """
    if USE_POSTGRES:
        return query.replace("?", "%s")
    return query


def _autoincrement_type() -> str:
    return "SERIAL PRIMARY KEY" if USE_POSTGRES else "INTEGER PRIMARY KEY AUTOINCREMENT"


def _now_func() -> str:
    return "NOW()" if USE_POSTGRES else "datetime('now')"


# ─────────────────────────────────────────────────────────────────────────────
# SCHEMA
# ─────────────────────────────────────────────────────────────────────────────

def init_db():
    """Create tables if they don't exist. Works for both SQLite and Postgres."""
    conn = get_connection()
    c = conn.cursor()

    pk = _autoincrement_type()
    now = _now_func()

    c.execute(f"""
        CREATE TABLE IF NOT EXISTS leads (
            id              {pk},
            full_name       TEXT,
            first_name      TEXT,
            last_name       TEXT,
            job_title       TEXT,
            company         TEXT,
            location        TEXT,
            linkedin_url    TEXT UNIQUE,
            email           TEXT,
            phone           TEXT,
            email_source    TEXT,
            scrape_segment  TEXT,
            created_at      TEXT DEFAULT ({now}),
            enriched_at     TEXT,
            stage           INTEGER DEFAULT 1
        )
    """)

    c.execute(f"""
        CREATE TABLE IF NOT EXISTS messages (
            id              {pk},
            lead_id         INTEGER REFERENCES leads(id),
            channel         TEXT,
            subject         TEXT,
            body            TEXT,
            generated_at    TEXT DEFAULT ({now}),
            sent_at         TEXT,
            status          TEXT DEFAULT 'draft',
            opened_at       TEXT,
            replied_at      TEXT,
            reply_text      TEXT,
            delivered_at    TEXT,
            failed_reason   TEXT,
            open_count      INTEGER DEFAULT 0
        )
    """)

    conn.commit()
    conn.close()
    print(f"Database initialised ({'Postgres' if USE_POSTGRES else 'SQLite'}).")


# ─────────────────────────────────────────────────────────────────────────────
# LEAD HELPERS
# ─────────────────────────────────────────────────────────────────────────────

def insert_lead(data: dict):
    conn = get_connection()
    c = conn.cursor()
    try:
        if USE_POSTGRES:
            c.execute("""
                INSERT INTO leads (full_name, first_name, last_name, job_title,
                                   company, location, linkedin_url, scrape_segment,
                                   email, phone, stage)
                VALUES (%(full_name)s, %(first_name)s, %(last_name)s, %(job_title)s,
                        %(company)s, %(location)s, %(linkedin_url)s, %(scrape_segment)s,
                        %(email)s, %(phone)s, %(stage)s)
                ON CONFLICT (linkedin_url) DO NOTHING
                RETURNING id
            """, {**data, "email": data.get("email"), "phone": data.get("phone"),
                  "stage": data.get("stage", 1)})
            row = c.fetchone()
            conn.commit()
            return row["id"] if row else None
        else:
            c.execute("""
                INSERT OR IGNORE INTO leads
                (full_name, first_name, last_name, job_title, company,
                 location, linkedin_url, scrape_segment, email, phone, stage)
                VALUES (:full_name, :first_name, :last_name, :job_title, :company,
                        :location, :linkedin_url, :scrape_segment, :email, :phone, :stage)
            """, {**data, "email": data.get("email"), "phone": data.get("phone"),
                  "stage": data.get("stage", 1)})
            conn.commit()
            return c.lastrowid if c.rowcount else None
    except Exception:
        conn.rollback()
        return None
    finally:
        conn.close()


def get_leads_for_enrichment() -> list:
    conn = get_connection()
    c = conn.cursor()
    c.execute(_q("SELECT * FROM leads WHERE stage = ? AND email IS NULL"), (1,))
    rows = c.fetchall()
    conn.close()
    return [dict(r) for r in rows]


def update_lead_enrichment(lead_id: int, email: str, phone: str, source: str):
    conn = get_connection()
    c = conn.cursor()
    now = _now_func()
    c.execute(_q(f"""
        UPDATE leads
        SET email = ?, phone = ?, email_source = ?,
            enriched_at = {now}, stage = 2
        WHERE id = ?
    """), (email, phone, source, lead_id))
    conn.commit()
    conn.close()


def get_leads_for_outreach() -> list:
    conn = get_connection()
    c = conn.cursor()
    c.execute(_q("SELECT * FROM leads WHERE stage = ? AND email IS NOT NULL"), (2,))
    rows = c.fetchall()
    conn.close()
    return [dict(r) for r in rows]


# ─────────────────────────────────────────────────────────────────────────────
# MESSAGE HELPERS
# ─────────────────────────────────────────────────────────────────────────────

def save_message(lead_id: int, channel: str, subject: str, body: str) -> int:
    conn = get_connection()
    c = conn.cursor()
    if USE_POSTGRES:
        c.execute("""
            INSERT INTO messages (lead_id, channel, subject, body)
            VALUES (%s, %s, %s, %s) RETURNING id
        """, (lead_id, channel, subject, body))
        msg_id = c.fetchone()["id"]
    else:
        c.execute("""
            INSERT INTO messages (lead_id, channel, subject, body)
            VALUES (?, ?, ?, ?)
        """, (lead_id, channel, subject, body))
        msg_id = c.lastrowid
    conn.commit()
    conn.close()
    return msg_id


def mark_message_sent(msg_id: int):
    conn = get_connection()
    c = conn.cursor()
    now = _now_func()
    c.execute(_q(f"UPDATE messages SET status='sent', sent_at={now} WHERE id=?"), (msg_id,))
    c.execute(_q("UPDATE leads SET stage=3 WHERE id=(SELECT lead_id FROM messages WHERE id=?)"), (msg_id,))
    conn.commit()
    conn.close()


def mark_message_failed(msg_id: int):
    conn = get_connection()
    c = conn.cursor()
    c.execute(_q("UPDATE messages SET status='failed' WHERE id=?"), (msg_id,))
    conn.commit()
    conn.close()


# ─────────────────────────────────────────────────────────────────────────────
# STATS
# ─────────────────────────────────────────────────────────────────────────────

def get_stats() -> dict:
    conn = get_connection()
    c = conn.cursor()
    c.execute("SELECT COUNT(*) AS n FROM leads")
    total = c.fetchone()["n"]
    c.execute(_q("SELECT COUNT(*) AS n FROM leads WHERE stage >= ?"), (1,))
    scraped = c.fetchone()["n"]
    c.execute(_q("SELECT COUNT(*) AS n FROM leads WHERE stage >= ?"), (2,))
    enriched = c.fetchone()["n"]
    c.execute(_q("SELECT COUNT(*) AS n FROM leads WHERE stage >= ?"), (3,))
    messaged = c.fetchone()["n"]
    c.execute(_q("SELECT COUNT(*) AS n FROM messages WHERE status=?"), ("sent",))
    sent = c.fetchone()["n"]
    conn.close()
    return {"total": total, "scraped": scraped, "enriched": enriched,
            "messaged": messaged, "sent": sent}


# Backwards-compat alias
DATABASE_PATH = None
try:
    from config.settings import DATABASE_PATH as _DP
    DATABASE_PATH = _DP
except Exception:
    pass
