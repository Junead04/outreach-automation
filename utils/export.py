"""
utils/export.py
===============
Export leads database to CSV or Excel.
"""

import csv
import os
import sqlite3
from datetime import datetime
from config.settings import DATABASE_PATH


def export_to_csv(output_path: str = None) -> str:
    if not output_path:
        output_path = f"leads_export_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"

    conn = sqlite3.connect(DATABASE_PATH)
    conn.row_factory = sqlite3.Row
    rows = conn.execute("SELECT * FROM leads ORDER BY created_at DESC").fetchall()
    conn.close()

    if not rows:
        print("No leads to export.")
        return ""

    with open(output_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows([dict(r) for r in rows])

    print(f"Exported {len(rows)} leads to {output_path}")
    return output_path


def export_to_excel(output_path: str = None) -> str:
    try:
        import openpyxl
    except ImportError:
        print("Run: pip install openpyxl")
        return ""

    if not output_path:
        output_path = f"leads_export_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx"

    conn = sqlite3.connect(DATABASE_PATH)
    conn.row_factory = sqlite3.Row
    rows = conn.execute("SELECT * FROM leads ORDER BY created_at DESC").fetchall()
    conn.close()

    if not rows:
        print("No leads to export.")
        return ""

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Leads"

    headers = list(rows[0].keys())
    ws.append(headers)
    for row in rows:
        ws.append(list(dict(row).values()))

    # Auto-width columns
    for col in ws.columns:
        max_len = max(len(str(cell.value or "")) for cell in col)
        ws.column_dimensions[col[0].column_letter].width = min(max_len + 4, 40)

    wb.save(output_path)
    print(f"Exported {len(rows)} leads to {output_path}")
    return output_path
