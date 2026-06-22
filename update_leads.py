"""
update_leads.py
================
Updates all leads in database to point to your own
email and phone for demo/testing purposes.

Run: python update_leads.py
"""

import sqlite3
import os

DATABASE_PATH = "database/leads.db"

# ── Change these to your own details ──────────────────────────────────────────
YOUR_EMAIL = "juneadjunead84@gmail.com"
YOUR_PHONE = "+917483494846"
# ─────────────────────────────────────────────────────────────────────────────

if not os.path.exists(DATABASE_PATH):
    print("No database found. Run Stage 1 first:")
    print("  python main.py --stage 1 --demo --limit 5")
    exit()

conn = sqlite3.connect(DATABASE_PATH)

# Count leads
total = conn.execute("SELECT COUNT(*) FROM leads").fetchone()[0]
print(f"\nFound {total} leads in database.")

if total == 0:
    print("No leads found. Run Stage 1 first.")
    conn.close()
    exit()

# Update all leads
conn.execute(f"""
    UPDATE leads
    SET email = '{YOUR_EMAIL}',
        phone = '{YOUR_PHONE}',
        stage = 2
""")
conn.commit()

# Verify
updated = conn.execute(
    f"SELECT COUNT(*) FROM leads WHERE email = '{YOUR_EMAIL}'"
).fetchone()[0]

conn.close()

print(f"Updated {updated} leads:")
print(f"  Email → {YOUR_EMAIL}")
print(f"  Phone → {YOUR_PHONE}")
print(f"  Stage → 2 (Enriched)")
print("\nNow run:")
print("  python main.py --stage 3 --channel email")
print("  python main.py --stage 3 --channel whatsapp")
