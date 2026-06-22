"""
dashboard.py
=============
Simple terminal dashboard to inspect your leads and messages.

Usage:
    python dashboard.py           # Show overview stats
    python dashboard.py --leads   # List all leads
    python dashboard.py --messages # List all messages
    python dashboard.py --drafts  # Show unsent draft messages
"""

import argparse
import sqlite3
from config.settings import DATABASE_PATH
from utils.database import get_stats, init_db


def print_stats():
    stats = get_stats()
    print("\n" + "="*50)
    print("  OUTREACH PIPELINE — DASHBOARD")
    print("="*50)
    print(f"  Total leads        : {stats['total']}")
    print(f"  Stage 1 (scraped)  : {stats['scraped']}")
    print(f"  Stage 2 (enriched) : {stats['enriched']}")
    print(f"  Stage 3 (messaged) : {stats['messaged']}")
    print(f"  Messages sent      : {stats['sent']}")
    print("="*50 + "\n")


def list_leads(limit: int = 30):
    conn = sqlite3.connect(DATABASE_PATH)
    conn.row_factory = sqlite3.Row
    rows = conn.execute(
        "SELECT id, full_name, job_title, company, email, phone, stage, created_at "
        "FROM leads ORDER BY created_at DESC LIMIT ?",
        (limit,)
    ).fetchall()
    conn.close()

    if not rows:
        print("No leads found.")
        return

    print(f"\n{'ID':<5} {'Name':<22} {'Title':<28} {'Company':<22} {'Email':<30} {'Stage'}")
    print("-" * 115)
    for r in rows:
        stage_label = {1: "Scraped", 2: "Enriched", 3: "Messaged"}.get(r["stage"], "?")
        email = r["email"] or "-"
        print(
            f"{r['id']:<5} {str(r['full_name'])[:21]:<22} "
            f"{str(r['job_title'] or '')[:27]:<28} "
            f"{str(r['company'] or '')[:21]:<22} "
            f"{email[:29]:<30} {stage_label}"
        )
    print()


def list_messages(status_filter: str = None, limit: int = 30):
    conn = sqlite3.connect(DATABASE_PATH)
    conn.row_factory = sqlite3.Row

    query = """
        SELECT m.id, l.full_name, l.email, m.channel, m.subject, m.status,
               m.generated_at, m.sent_at
        FROM messages m
        JOIN leads l ON m.lead_id = l.id
    """
    params = []
    if status_filter:
        query += " WHERE m.status = ?"
        params.append(status_filter)
    query += " ORDER BY m.generated_at DESC LIMIT ?"
    params.append(limit)

    rows = conn.execute(query, params).fetchall()
    conn.close()

    label = f"({status_filter})" if status_filter else ""
    print(f"\nMessages {label}:")
    print(f"{'ID':<5} {'Lead':<20} {'Channel':<10} {'Status':<10} {'Subject':<40} {'Sent At'}")
    print("-" * 100)
    for r in rows:
        sent_at = r["sent_at"] or "-"
        subject = (r["subject"] or "(no subject)")[:39]
        print(
            f"{r['id']:<5} {str(r['full_name'])[:19]:<20} "
            f"{r['channel']:<10} {r['status']:<10} "
            f"{subject:<40} {sent_at}"
        )
    print()


def show_draft(msg_id: int):
    """Print a specific draft message in full."""
    conn = sqlite3.connect(DATABASE_PATH)
    conn.row_factory = sqlite3.Row
    row = conn.execute(
        "SELECT m.*, l.full_name, l.email, l.phone FROM messages m "
        "JOIN leads l ON m.lead_id = l.id WHERE m.id = ?",
        (msg_id,)
    ).fetchone()
    conn.close()

    if not row:
        print(f"Message #{msg_id} not found.")
        return

    print(f"\n{'='*60}")
    print(f"  Message #{row['id']} — {row['status'].upper()}")
    print(f"{'='*60}")
    print(f"  To      : {row['full_name']} <{row['email'] or row['phone'] or '?'}>")
    print(f"  Channel : {row['channel']}")
    if row['subject']:
        print(f"  Subject : {row['subject']}")
    print(f"\n{row['body']}\n")


def main():
    init_db()

    parser = argparse.ArgumentParser(description="Outreach pipeline dashboard")
    parser.add_argument("--leads",    action="store_true", help="List all leads")
    parser.add_argument("--messages", action="store_true", help="List all messages")
    parser.add_argument("--drafts",   action="store_true", help="List draft messages")
    parser.add_argument("--msg",      type=int,            help="Show a specific message by ID")
    parser.add_argument("--limit",    type=int, default=30, help="Rows to show (default 30)")
    args = parser.parse_args()

    print_stats()

    if args.leads:
        list_leads(args.limit)
    if args.messages:
        list_messages(limit=args.limit)
    if args.drafts:
        list_messages(status_filter="draft", limit=args.limit)
    if args.msg:
        show_draft(args.msg)

    if not any([args.leads, args.messages, args.drafts, args.msg]):
        print("  Run with --leads, --messages, --drafts, or --msg <id> for details.")
        print("  Example: python dashboard.py --leads\n")


if __name__ == "__main__":
    main()
