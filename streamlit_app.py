"""
streamlit_app.py — Complete Outreach Automation UI
Run: streamlit run streamlit_app.py
"""

import sys, os, io, csv
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import pandas as pd
import streamlit as st
import plotly.graph_objects as go

from utils.database import init_db, get_stats, DATABASE_PATH
from tracking.tracker import (
    init_tracking_db, get_channel_stats, get_channel_history,
    get_daily_stats, get_funnel_stats, mark_opened, mark_replied,
)

# ── Page config ───────────────────────────────────────────────────────────────
st.set_page_config(page_title="Outreach AI", page_icon="⚡", layout="wide")

st.markdown("""
<style>
.stApp { background: #0D1117; color: #E6EDF3; }
.main .block-container { padding: 2rem 2.5rem; max-width: 1400px; }
section[data-testid="stSidebar"] { background: #161B22; border-right: 1px solid #30363D; }
section[data-testid="stSidebar"] * { color: #E6EDF3 !important; }
h1 { color: #7C83FD !important; font-size: 2rem !important; font-weight: 700 !important; }
h2 { color: #E6EDF3 !important; font-size: 1.3rem !important; font-weight: 600 !important; }
h3 { color: #8B949E !important; font-size: 1rem !important; }
[data-testid="metric-container"] {
    background: #161B22 !important; border: 1px solid #30363D !important;
    border-radius: 12px !important; padding: 20px !important;
}
[data-testid="stMetricValue"] { color: #E6EDF3 !important; font-size: 2.2rem !important; font-weight: 700 !important; }
[data-testid="stMetricLabel"] { color: #8B949E !important; font-size: 0.75rem !important; text-transform: uppercase !important; }
[data-testid="stMetricDelta"] { font-size: 0.8rem !important; }
.stButton button, .stButton button:hover, .stButton button:active,
.stButton button:focus { background-color: #21262D !important; color: #E6EDF3 !important; border: 1px solid #30363D !important; }
.stButton button:hover { background-color: #30363D !important; border-color: #7C83FD !important; }
.stTextInput input, .stNumberInput input {
    background: #0D1117 !important; border: 1px solid #30363D !important;
    color: #E6EDF3 !important; border-radius: 8px !important;
}
.stSelectbox > div > div {
    background: #0D1117 !important; border: 1px solid #30363D !important;
    color: #E6EDF3 !important; border-radius: 8px !important;
}
.stTextInput label, .stNumberInput label, .stSelectbox label,
.stSlider label, .stRadio label, .stToggle label {
    color: #8B949E !important; font-size: 13px !important; font-weight: 500 !important;
}
p, li { color: #E6EDF3 !important; }
[data-testid="stDataFrame"] { border: 1px solid #30363D !important; border-radius: 10px !important; }
hr { border-color: #30363D !important; }
.stTabs [data-baseweb="tab"] { color: #8B949E !important; font-size: 14px !important; }
.stTabs [aria-selected="true"] { color: #7C83FD !important; border-bottom-color: #7C83FD !important; }
.stDownloadButton button { background: #238636 !important; color: white !important; border: none !important; border-radius: 8px !important; }
.stAlert { border-radius: 8px !important; }
[data-testid="stExpander"] { background: #0D1117 !important; }
[data-testid="stExpander"] details { background: #0D1117 !important; }
[data-testid="stExpander"] summary { background: #161B22 !important; color: #E6EDF3 !important; }
[data-testid="stExpanderDetails"] { background: #0D1117 !important; color: #E6EDF3 !important; }
[data-testid="stExpanderDetails"] strong { color: #E6EDF3 !important; }
[data-testid="stExpanderDetails"] p { color: #E6EDF3 !important; }
.stLinkButton > a { background: #25D366 !important; color: white !important; border: none !important; border-radius: 8px !important; font-weight: 600 !important; text-decoration: none !important; }
.stLinkButton > a:hover { background: #1EBE57 !important; color: white !important; }
.stLinkButton p { color: white !important; }
.stTextArea textarea { background: #0D1117 !important; color: #E6EDF3 !important; border: 1px solid #30363D !important; border-radius: 8px !important; font-size: 14px !important; line-height: 1.6 !important; }
.stTextArea textarea:disabled { background: #0D1117 !important; color: #E6EDF3 !important; -webkit-text-fill-color: #E6EDF3 !important; opacity: 1 !important; }
.stTextArea label { color: #8B949E !important; font-size: 13px !important; font-weight: 500 !important; }
</style>
""", unsafe_allow_html=True)

# ── Init ──────────────────────────────────────────────────────────────────────
init_db()
init_tracking_db()


# ── Helpers ───────────────────────────────────────────────────────────────────
def get_all_leads(stage_filter=None, search=None):
    from utils.database import get_connection, _q
    conn = get_connection()
    c = conn.cursor()
    q = "SELECT * FROM leads WHERE 1=1"
    params = []
    if stage_filter:
        q += " AND stage = ?"; params.append(stage_filter)
    if search:
        q += " AND (full_name LIKE ? OR company LIKE ? OR job_title LIKE ?)"
        params += [f"%{search}%"] * 3
    q += " ORDER BY created_at DESC LIMIT 500"
    c.execute(_q(q), params)
    rows = c.fetchall()
    conn.close()
    return [dict(r) for r in rows]


def run_pipeline(stage, segment, limit, demo, channel, test_email="", test_phone=""):
    """Run pipeline stages directly in-process — works on Streamlit Cloud."""
    from main import run_stage1, run_stage2, run_stage3
    log_area   = st.empty()
    status_box = st.empty()
    lines      = []
    def log(text):
        lines.append(str(text))
        log_area.code("\n".join(lines[-40:]), language="bash")
    test_email = test_email.strip() if test_email else None
    test_phone = test_phone.strip() if test_phone else None
    try:
        if stage in ("all", "1", 1):
            run_stage1(segment, limit, demo=demo, log=log)
        if stage in ("all", "2", 2):
            run_stage2(log=log)
        if stage in ("all", "3", 3):
            run_stage3(channel, test_email=test_email, test_phone=test_phone,
                       auto_send=True, log=log)
        status_box.success("✅ Stage completed successfully!")
    except Exception as e:
        log(f"ERROR: {e}")
        status_box.error(f"❌ Failed: {e}")


# ── Sidebar ───────────────────────────────────────────────────────────────────
with st.sidebar:
    st.markdown("## ⚡ Outreach AI")
    st.caption("Automation Pipeline")
    st.divider()
    page = st.radio("Navigation", [
        "🏠  Dashboard", "▶️  Run Pipeline", "👥  Leads",
        "📊  Analytics", "✉️  Email History",
        "💬  WhatsApp History", "🔗  LinkedIn History",
    ], label_visibility="collapsed")
    st.divider()
    s = get_stats()
    c1, c2 = st.columns(2)
    c1.metric("Leads",    s["total"])
    c2.metric("Enriched", s["enriched"])
    c1.metric("Messaged", s["messaged"])
    c2.metric("Sent",     s["sent"])


# ══════════════════════════════════════════════════════════════════════════════
# DASHBOARD
# ══════════════════════════════════════════════════════════════════════════════
if "Dashboard" in page:
    st.title("Dashboard")
    st.caption("Overview of your outreach pipeline")
    stats = get_stats()
    c1,c2,c3,c4 = st.columns(4)
    c1.metric("Total Leads", stats["total"])
    c2.metric("Enriched",    stats["enriched"])
    c3.metric("Messaged",    stats["messaged"])
    c4.metric("Sent",        stats["sent"])
    st.divider()
    st.subheader("Pipeline Stages")
    cols = st.columns(4)
    for col,(num,title,sub,color) in zip(cols,[
        ("1","LinkedIn Scrape","Apify","#7C83FD"),
        ("2","Enrichment","Hunter.io","#F0883E"),
        ("3","AI Messages","Groq","#3FB950"),
        ("4","Delivery","Email / WhatsApp","#F85149"),
    ]):
        col.markdown(f"""<div style="background:#161B22;border:1px solid #30363D;
        border-top:3px solid {color};border-radius:10px;padding:16px;text-align:center">
        <div style="width:28px;height:28px;border-radius:50%;background:{color}22;
        color:{color};font-size:12px;font-weight:700;display:flex;align-items:center;
        justify-content:center;margin:0 auto 8px">{num}</div>
        <div style="font-size:13px;font-weight:600;color:#E6EDF3">{title}</div>
        <div style="font-size:11px;color:#8B949E;margin-top:2px">{sub}</div>
        </div>""", unsafe_allow_html=True)
    st.divider()
    st.subheader("Channel Breakdown")
    ch_cols = st.columns(3)
    for col,channel,icon,color in [
        (ch_cols[0],"email","✉️ Email","#7C83FD"),
        (ch_cols[1],"whatsapp","💬 WhatsApp","#3FB950"),
        (ch_cols[2],"linkedin","🔗 LinkedIn","#58A6FF"),
    ]:
        s = get_channel_stats(channel)
        with col:
            st.markdown(f"**{icon}**")
            a,b = st.columns(2)
            a.metric("Sent",    s["sent"])
            b.metric("Opened",  s["opened"],  delta=f"{s['open_rate']}%"  if s["sent"] else None)
            a.metric("Replied", s["replied"], delta=f"{s['reply_rate']}%" if s["sent"] else None)
            b.metric("Failed",  s["failed"])
    st.divider()
    st.subheader("Recent Leads")
    leads = get_all_leads()
    if leads:
        st.dataframe([{
            "Name":    l.get("full_name") or "—",
            "Title":   l.get("job_title") or "—",
            "Company": l.get("company")   or "—",
            "Email":   l.get("email")     or "—",
            "Phone":   l.get("phone")     or "—",
            "Stage":   {1:"Scraped",2:"Enriched",3:"Messaged"}.get(l.get("stage",1),"—"),
        } for l in leads[:10]], use_container_width=True, height=300)
    else:
        st.info("No leads yet. Go to Run Pipeline to get started.")


# ══════════════════════════════════════════════════════════════════════════════
# RUN PIPELINE
# ══════════════════════════════════════════════════════════════════════════════
elif "Run Pipeline" in page:
    st.title("Run Pipeline")
    st.caption("Scrape LinkedIn → Enrich with emails → Generate AI messages → Send")
    st.subheader("⚙️ Configuration")
    col1,col2,col3 = st.columns(3)
    with col1:
        segment   = st.text_input("Target Segment", value="CTO healthcare India")
        limit     = st.number_input("Leads Limit", 1, 500, 5)
    with col2:
        channel   = st.selectbox("Outreach Channel", ["email","whatsapp","linkedin"])
        demo_mode = st.toggle("Demo Mode (no API credits)", value=True)
    with col3:
        st.markdown("**📧 Demo Testing**")
        st.caption("Send to yourself while showing real lead data in dashboard")
        test_email = st.text_input("Your Test Email", placeholder="juneadjunead84@gmail.com")
        test_phone = st.text_input("Your Test Phone", placeholder="+917483494846")

    st.divider()
    st.subheader("🗄️ Database")
    col_db1, col_db2 = st.columns(2)
    with col_db1:
        cur = get_stats()
        st.caption(f"Current: {cur['total']} leads | {cur['sent']} sent")
        if st.button("🗑️ Clear Database (Start Fresh)", use_container_width=True):
            if os.path.exists("database/leads.db"):
                os.remove("database/leads.db")
            init_db(); init_tracking_db()
            st.success("✅ Database cleared!")
            st.rerun()
    with col_db2:
        exp_leads = get_all_leads()
        if exp_leads:
            out = io.StringIO()
            exp_data = [{"Name":l.get("full_name") or "—","Company":l.get("company") or "—",
                         "Email":l.get("email") or "—","Phone":l.get("phone") or "—"} for l in exp_leads]
            w = csv.DictWriter(out, fieldnames=exp_data[0].keys())
            w.writeheader(); w.writerows(exp_data)
            st.download_button("⬇️ Backup Before Clearing", out.getvalue(),
                               "backup.csv", "text/csv", use_container_width=True)

    st.divider()
    st.subheader("▶️ Run Stages")
    if test_email:
        st.info(f"📧 Emails → **{test_email}**. Real lead data shown in dashboard.")
    else:
        st.warning("⚠️ No test email set — emails will go to real lead addresses.")

    col1,col2,col3,col4 = st.columns(4)
    b1 = col1.button("1️⃣ Scrape LinkedIn",  use_container_width=True)
    b2 = col2.button("2️⃣ Enrich Leads",     use_container_width=True)
    b3 = col3.button("3️⃣ Generate & Send",  use_container_width=True)
    b4 = col4.button("▶️ Run ALL Stages",    use_container_width=True)

    st.divider()
    st.subheader("📋 Live Output")
    if b1: run_pipeline(1, segment, limit, demo_mode, channel, test_email, test_phone); st.rerun()
    if b2: run_pipeline(2, segment, limit, demo_mode, channel, test_email, test_phone); st.rerun()
    if b3: run_pipeline(3, segment, limit, demo_mode, channel, test_email, test_phone); st.rerun()
    if b4: run_pipeline("all", segment, limit, demo_mode, channel, test_email, test_phone); st.rerun()

    st.divider()
    stats = get_stats()
    c1,c2,c3,c4 = st.columns(4)
    c1.metric("Total Leads", stats["total"])
    c2.metric("Enriched",    stats["enriched"])
    c3.metric("Messaged",    stats["messaged"])
    c4.metric("Sent",        stats["sent"])


# ══════════════════════════════════════════════════════════════════════════════
# LEADS
# ══════════════════════════════════════════════════════════════════════════════
elif "Leads" in page:
    st.title("Leads")
    st.caption("All scraped and enriched contacts — real data from LinkedIn")
    col1,col2 = st.columns(2)
    stage_sel  = col1.selectbox("Filter by Stage", ["All","Scraped","Enriched","Messaged"])
    search_val = col2.text_input("Search", placeholder="Name, company, title...")
    stage_num  = {"Scraped":1,"Enriched":2,"Messaged":3}.get(stage_sel)
    leads = get_all_leads(stage_filter=stage_num, search=search_val or None)
    st.markdown(f"**{len(leads)} leads found**")
    if leads:
        stage_map = {1:"Scraped",2:"Enriched",3:"Messaged"}
        data = [{"Name":l.get("full_name") or "—","Title":l.get("job_title") or "—",
                 "Company":l.get("company") or "—","Location":l.get("location") or "—",
                 "Email":l.get("email") or "—","Phone":l.get("phone") or "—",
                 "Stage":stage_map.get(l.get("stage",1),"—"),
                 "Added":(l.get("created_at") or "")[:10]} for l in leads]
        st.dataframe(data, use_container_width=True, height=500)
        out = io.StringIO()
        w = csv.DictWriter(out, fieldnames=data[0].keys())
        w.writeheader(); w.writerows(data)
        st.download_button("⬇️ Export CSV", out.getvalue(), "leads.csv", "text/csv")
    else:
        st.info("No leads found. Run Stage 1 to scrape LinkedIn.")


# ══════════════════════════════════════════════════════════════════════════════
# ANALYTICS
# ══════════════════════════════════════════════════════════════════════════════
elif "Analytics" in page:
    st.title("Analytics")
    st.caption("Performance stats across all channels")
    ch_sel = st.radio("Filter by channel", ["All","Email","WhatsApp","LinkedIn"], horizontal=True)
    ch_key = None if ch_sel=="All" else ch_sel.lower()
    s = get_channel_stats(ch_key)
    c1,c2,c3,c4,c5 = st.columns(5)
    c1.metric("Total",   s["total"])
    c2.metric("Sent",    s["sent"])
    c3.metric("Opened",  s["opened"],  delta=f"{s['open_rate']}% rate"  if s["sent"] else None)
    c4.metric("Replied", s["replied"], delta=f"{s['reply_rate']}% rate" if s["sent"] else None)
    c5.metric("Failed",  s["failed"])
    st.divider()
    col1,col2 = st.columns(2)
    with col1:
        st.subheader("Channel Comparison")
        chs = ["Email","WhatsApp","LinkedIn"]
        cst = [get_channel_stats(c.lower()) for c in chs]
        fig = go.Figure()
        for metric,color in [("sent","#7C83FD"),("opened","#3FB950"),("replied","#F0883E")]:
            fig.add_trace(go.Bar(name=metric.title(), x=chs, y=[c[metric] for c in cst], marker_color=color))
        fig.update_layout(barmode="group", paper_bgcolor="#0D1117", plot_bgcolor="#161B22",
                          font_color="#E6EDF3", height=300, margin=dict(t=20,b=20),
                          legend=dict(bgcolor="#161B22"), xaxis=dict(gridcolor="#30363D"),
                          yaxis=dict(gridcolor="#30363D"))
        st.plotly_chart(fig, use_container_width=True)
    with col2:
        st.subheader("Outreach Funnel")
        f = get_funnel_stats()
        labels = ["Scraped","Enriched","Messaged","Sent","Opened","Replied"]
        values = [f["scraped"],f["enriched"],f["messaged"],f["sent"],f["opened"],f["replied"]]
        fig2 = go.Figure(go.Funnel(y=labels, x=values, textinfo="value+percent initial",
                                   marker=dict(color=["#7C83FD","#8B949E","#F0883E","#3FB950","#58A6FF","#BC8CFF"])))
        fig2.update_layout(paper_bgcolor="#0D1117", font_color="#E6EDF3", height=300, margin=dict(t=20,b=20))
        st.plotly_chart(fig2, use_container_width=True)
    st.divider()
    st.subheader("Daily Trend")
    days  = st.select_slider("Period", [7,14,30,60], value=30)
    daily = get_daily_stats(days)
    if daily:
        dates = [d["date"] for d in daily]
        fig3  = go.Figure()
        fig3.add_trace(go.Scatter(x=dates, y=[d["sent"]    for d in daily], name="Sent",    line=dict(color="#7C83FD",width=2)))
        fig3.add_trace(go.Scatter(x=dates, y=[d["opened"]  for d in daily], name="Opened",  line=dict(color="#3FB950",width=2)))
        fig3.add_trace(go.Scatter(x=dates, y=[d["replied"] for d in daily], name="Replied", line=dict(color="#F0883E",width=2)))
        fig3.update_layout(paper_bgcolor="#0D1117", plot_bgcolor="#161B22", font_color="#E6EDF3",
                           height=280, margin=dict(t=20,b=20), xaxis=dict(gridcolor="#30363D"),
                           yaxis=dict(gridcolor="#30363D"), legend=dict(bgcolor="#161B22"))
        st.plotly_chart(fig3, use_container_width=True)
    else:
        st.info("No trend data yet. Send some messages first.")


# ══════════════════════════════════════════════════════════════════════════════
# HISTORY — shared across Email / WhatsApp / LinkedIn
# ══════════════════════════════════════════════════════════════════════════════
def show_history(channel, icon):
    st.title(f"{icon} {channel.title()} History")
    st.caption(f"Track {channel} outreach — sent, opened, replied, failed")

    # Stats row
    s = get_channel_stats(channel)
    c1,c2,c3,c4,c5 = st.columns(5)
    c1.metric("Total",   s["total"])
    c2.metric("Sent",    s["sent"])
    c3.metric("Opened",  s["opened"],  delta=f"{s['open_rate']}%"  if s["sent"] else None)
    c4.metric("Replied", s["replied"], delta=f"{s['reply_rate']}%" if s["sent"] else None)
    c5.metric("Failed",  s["failed"])

    # Donut chart
    if s["sent"] > 0:
        replied_val = int(s["replied"])
        opened_val  = int(max(0, s["opened"] - s["replied"]))
        sent_val    = int(max(0, s["sent"]   - s["opened"]))
        failed_val  = int(s["failed"])
        labels = list(map(str, ["Replied","Opened (no reply)","Sent (not opened)","Failed"]))
        values = list(map(int, [replied_val, opened_val, sent_val, failed_val]))
        colors = list(map(str, ["#7C83FD","#3FB950","#F0883E","#F85149"]))
        fig = go.Figure(data=[go.Pie(labels=labels, values=values, hole=0.55,
                                     marker=dict(colors=colors))])
        fig.update_layout(paper_bgcolor="#0D1117", font_color="#E6EDF3",
                          height=220, margin=dict(t=10,b=10,l=10,r=10),
                          legend=dict(bgcolor="#161B22", font=dict(size=11)))
        st.plotly_chart(fig, use_container_width=True)

    st.divider()

    # Filters
    col1,col2 = st.columns(2)
    status_sel = col1.selectbox("Status", ["All","sent","draft","failed"], key=f"st_{channel}")
    search_val = col2.text_input("Search", placeholder="Name or company...", key=f"sr_{channel}")

    msgs = get_channel_history(
        channel=channel,
        status=None if status_sel=="All" else status_sel,
        search=search_val or None,
    )

    st.markdown(f"**{len(msgs)} messages**")
    if not msgs:
        st.info(f"No {channel} messages found.")
        return

    for msg in msgs:
        opened  = bool(msg.get("opened_at"))
        replied = bool(msg.get("replied_at"))
        status  = msg.get("status","draft")

        if replied:           badge = "🟣 Replied"
        elif opened:          badge = "🔵 Opened"
        elif status=="sent":  badge = "🟢 Sent"
        elif status=="failed":badge = "🔴 Failed"
        else:                 badge = "⚪ Draft"

        name    = msg.get("full_name") or "—"
        company = msg.get("company")   or "—"
        subject = msg.get("subject")   or "(no subject)"

        # ── Quick-action row (mark without expanding) ──────────────────────
        qcol1, qcol2, qcol3 = st.columns([5, 1.4, 1.6])
        with qcol1:
            st.markdown(f"{badge}  ·  **{name}** @ {company}  ·  {subject}")
        with qcol2:
            if not opened:
                if st.button("Opened", key=f"qopen_{msg['id']}_{channel}",
                              help="Mark as opened"):
                    mark_opened(msg["id"]); st.rerun()
            else:
                st.caption("✓ opened")
        with qcol3:
            if not replied:
                if st.button("Replied", key=f"qreply_{msg['id']}_{channel}",
                              help="Mark as replied"):
                    mark_replied(msg["id"], "Replied"); st.rerun()
            else:
                st.caption("✓ replied")

        # ── Expandable detail card ─────────────────────────────────────────
        with st.expander("View details"):
            col1, col2 = st.columns(2)
            with col1:
                st.markdown(f"**Name:** {name}")
                st.markdown(f"**Title:** {msg.get('job_title') or '—'}")
                st.markdown(f"**Company:** {company}")
                if channel == "email":
                    real_email = msg.get("email") or "—"
                    st.markdown(f"**Real Email:** `{real_email}`")
                    st.caption("Emails sent to your test address for demo")
                elif channel == "whatsapp":
                    real_phone = msg.get("phone") or ""
                    st.markdown(f"**Phone:** {real_phone or '—'}")
                    if real_phone:
                        import urllib.parse
                        clean = "".join(c for c in real_phone if c.isdigit())
                        wa_url = f"https://wa.me/{clean}?text={urllib.parse.quote(msg.get('body',''))}"
                        st.link_button("💬 Open in WhatsApp & Send", wa_url, use_container_width=True)
                elif channel == "linkedin":
                    li_url = msg.get("linkedin_url") or ""
                    st.markdown(f"**LinkedIn:** {li_url or '—'}")
                    if li_url:
                        st.link_button("🔗 Open LinkedIn Profile", li_url, use_container_width=True)
                        st.code(msg.get("body",""), language=None)
                        st.caption("👆 Copy message above → paste in LinkedIn DM → send")

            with col2:
                st.markdown(f"**Status:** {status}")
                st.markdown(f"**Generated:** {(msg.get('generated_at') or '')[:16]}")
                if msg.get("sent_at"):
                    st.markdown(f"**Sent:** {msg['sent_at'][:16]}")
                if msg.get("opened_at"):
                    st.markdown(f"**Opened:** {msg['opened_at'][:16]} ({msg.get('open_count') or 1}x)")
                if msg.get("replied_at"):
                    st.markdown(f"**Replied:** {msg['replied_at'][:16]}")
                if msg.get("failed_reason"):
                    st.markdown(f"**Fail reason:** {msg['failed_reason']}")

            if msg.get("subject"):
                st.markdown(f"**Subject:** `{msg['subject']}`")
            st.text_area("Message", msg.get("body") or "", height=130, disabled=True,
                          key=f"body_{msg['id']}_{channel}")
            if msg.get("reply_text"):
                st.success(f"**Reply received:** {msg['reply_text']}")

            st.divider()
            st.markdown("**Actions:**")
            bcol1, bcol2 = st.columns(2)

            if not opened:
                if bcol1.button("👁 Mark Opened", key=f"op_{msg['id']}_{channel}",
                                 use_container_width=True):
                    mark_opened(msg["id"]); st.success("Marked as opened!"); st.rerun()

            if not replied:
                reply_txt = st.text_input("Paste their reply (optional)",
                                           key=f"rt_{msg['id']}_{channel}",
                                           placeholder="Their reply text...")
                if bcol2.button("✅ Mark Replied", key=f"rp_{msg['id']}_{channel}",
                                 use_container_width=True):
                    mark_replied(msg["id"], reply_txt or "Replied")
                    st.success("Marked as replied!"); st.rerun()

            # Email — Send Now to real contact
            if channel == "email":
                st.markdown("---")
                st.markdown("**📤 Send to real contact:**")
                send_to = st.text_input("Email address",
                                         value=msg.get("email") or "",
                                         key=f"se_{msg['id']}",
                                         help="Edit to send to real lead email")
                if st.button(f"✉️ Send Email Now → {send_to or '...'}",
                              key=f"sn_{msg['id']}_{channel}",
                              use_container_width=True,
                              disabled=not send_to.strip()):
                    from stage3_outreach.email_sender import send_email
                    from utils.database import mark_message_sent, mark_message_failed
                    ok = send_email(to_address=send_to.strip(),
                                    subject=msg.get("subject",""),
                                    body=msg.get("body",""), msg_id=msg["id"])
                    if ok:
                        mark_message_sent(msg["id"])
                        st.success(f"✅ Sent to {send_to}!"); st.rerun()
                    else:
                        st.error("❌ Send failed. Check Gmail credentials in .env")


if "Email History"    in page: show_history("email",    "✉️")
if "WhatsApp History" in page: show_history("whatsapp", "💬")
if "LinkedIn History" in page: show_history("linkedin", "🔗")