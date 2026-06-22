"""
web/app.py
===========
Flask web server — provides a browser UI for the outreach automation pipeline.

Run with:
    python web/app.py

Then open: http://localhost:5000
"""

import sys, os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import sqlite3
import subprocess
import threading
import json
from datetime import datetime
from flask import Flask, render_template, request, jsonify, Response
import queue

from utils.database import init_db, get_stats, DATABASE_PATH

app = Flask(__name__)
log_queue = queue.Queue()

# ── Helpers ───────────────────────────────────────────────────────────────────

def get_leads(limit=200, stage=None, search=None):
    conn = sqlite3.connect(DATABASE_PATH)
    conn.row_factory = sqlite3.Row
    q = "SELECT * FROM leads"
    conditions, params = [], []
    if stage:
        conditions.append("stage = ?"); params.append(stage)
    if search:
        conditions.append("(full_name LIKE ? OR company LIKE ? OR job_title LIKE ?)")
        params += [f"%{search}%", f"%{search}%", f"%{search}%"]
    if conditions:
        q += " WHERE " + " AND ".join(conditions)
    q += " ORDER BY created_at DESC LIMIT ?"
    params.append(limit)
    rows = conn.execute(q, params).fetchall()
    conn.close()
    return [dict(r) for r in rows]

def get_messages(status=None, limit=100):
    conn = sqlite3.connect(DATABASE_PATH)
    conn.row_factory = sqlite3.Row
    q = """SELECT m.*, l.full_name, l.email, l.company, l.job_title
           FROM messages m JOIN leads l ON m.lead_id = l.id"""
    params = []
    if status:
        q += " WHERE m.status = ?"; params.append(status)
    q += " ORDER BY m.generated_at DESC LIMIT ?"
    params.append(limit)
    rows = conn.execute(q, params).fetchall()
    conn.close()
    return [dict(r) for r in rows]

# ── Routes ────────────────────────────────────────────────────────────────────

@app.route("/")
def index():
    init_db()
    stats = get_stats()
    return render_template("index.html", stats=stats)

@app.route("/api/stats")
def api_stats():
    return jsonify(get_stats())

@app.route("/api/leads")
def api_leads():
    stage  = request.args.get("stage")
    search = request.args.get("search")
    leads  = get_leads(stage=stage, search=search)
    return jsonify(leads)

@app.route("/api/messages")
def api_messages():
    status = request.args.get("status")
    return jsonify(get_messages(status=status))

@app.route("/api/run", methods=["POST"])
def api_run():
    """Run a pipeline stage as a subprocess, stream logs back via SSE."""
    data    = request.json
    stage   = data.get("stage", "all")
    segment = data.get("segment", "CTO healthcare India")
    limit   = data.get("limit", 10)
    demo    = data.get("demo", False)
    channel = data.get("channel", "email")

    cmd = [sys.executable, "main.py"]
    if stage != "all":
        cmd += ["--stage", str(stage)]
    if stage in ("all", "1"):
        cmd += ["--segment", segment, "--limit", str(limit)]
        if demo:
            cmd.append("--demo")
    if stage in ("all", "3"):
        cmd += ["--channel", channel]

    def run_in_thread():
        try:
            proc = subprocess.Popen(
                cmd,
                cwd=os.path.abspath(os.path.join(os.path.dirname(__file__), "..")),
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                text=True, bufsize=1
            )
            for line in proc.stdout:
                log_queue.put({"type": "log", "text": line.rstrip()})
            proc.wait()
            log_queue.put({"type": "done", "code": proc.returncode})
        except Exception as e:
            log_queue.put({"type": "error", "text": str(e)})

    threading.Thread(target=run_in_thread, daemon=True).start()
    return jsonify({"status": "started"})

@app.route("/api/stream")
def api_stream():
    """SSE endpoint — streams log lines to the browser."""
    def event_stream():
        while True:
            try:
                msg = log_queue.get(timeout=30)
                yield f"data: {json.dumps(msg)}\n\n"
                if msg.get("type") in ("done", "error"):
                    break
            except queue.Empty:
                yield "data: {\"type\": \"ping\"}\n\n"
    return Response(event_stream(), mimetype="text/event-stream",
                    headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})

@app.route("/api/message/<int:msg_id>")
def api_message_detail(msg_id):
    conn = sqlite3.connect(DATABASE_PATH)
    conn.row_factory = sqlite3.Row
    row = conn.execute(
        "SELECT m.*, l.full_name, l.email, l.phone, l.company, l.job_title "
        "FROM messages m JOIN leads l ON m.lead_id = l.id WHERE m.id = ?", (msg_id,)
    ).fetchone()
    conn.close()
    return jsonify(dict(row) if row else {})

@app.route("/api/export")
def api_export():
    fmt = request.args.get("format", "csv")
    conn = sqlite3.connect(DATABASE_PATH)
    conn.row_factory = sqlite3.Row
    rows = conn.execute("SELECT * FROM leads ORDER BY created_at DESC").fetchall()
    conn.close()
    if not rows:
        return jsonify({"error": "No leads to export"}), 404
    if fmt == "csv":
        import csv, io
        out = io.StringIO()
        w = csv.DictWriter(out, fieldnames=rows[0].keys())
        w.writeheader(); w.writerows([dict(r) for r in rows])
        return Response(out.getvalue(), mimetype="text/csv",
                        headers={"Content-Disposition": "attachment; filename=leads.csv"})

if __name__ == "__main__":
    init_db()
    print("\n  Outreach Automation UI")
    print("  Open your browser: http://localhost:5000\n")
    app.run(debug=True, port=5000, threaded=True)
