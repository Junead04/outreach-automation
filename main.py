"""
main.py — Pipeline stages, usable BOTH as a CLI script and as importable functions.

CLI usage (local):
    python main.py --segment "CTO healthcare India" --limit 5
    python main.py --stage 1 --demo --limit 10

Direct import usage (Streamlit Cloud, or any code):
    from main import run_stage1, run_stage2, run_stage3
    run_stage1("CTO healthcare India", 5, demo=True)
"""

import argparse, sys, time
from utils.database import (
    init_db, get_leads_for_enrichment, get_leads_for_outreach,
    update_lead_enrichment, save_message, mark_message_sent,
    mark_message_failed
)
from utils.logger import get_logger
from config.settings import AUTO_SEND

logger = get_logger("main")


# ── Stage 1 ───────────────────────────────────────────────────────────────────
def run_stage1(segment, limit, demo=False, log=print):
    log("=" * 60)
    log("  STAGE 1 — LinkedIn Scraping")
    log("=" * 60)
    from stage1_scraper.linkedin_scraper import scrape, scrape_demo
    count = scrape_demo(segment, limit) if demo else scrape(segment, limit)
    log(f"  Done. {count} new leads saved.")
    return count


# ── Stage 2 ───────────────────────────────────────────────────────────────────
def run_stage2(log=print):
    log("=" * 60)
    log("  STAGE 2 — Email & Phone Enrichment")
    log("=" * 60)
    from stage2_enrichment.apollo_enricher import enrich_lead as apollo_enrich
    from stage2_enrichment.hunter_enricher import enrich_lead as hunter_enrich

    leads = get_leads_for_enrichment()
    if not leads:
        log("  No leads pending enrichment.")
        return 0

    log(f"  Found {len(leads)} leads to enrich...")
    enriched = 0

    for lead in leads:
        name = lead.get("full_name") or lead.get("first_name", "?")
        log(f"  Enriching: {name} @ {lead.get('company', '?')}")

        result = apollo_enrich(
            first_name=lead.get("first_name", ""),
            last_name=lead.get("last_name", ""),
            company=lead.get("company", ""),
            linkedin_url=lead.get("linkedin_url", ""),
        )
        source = "apollo"

        if not result.get("email"):
            result = hunter_enrich(
                first_name=lead.get("first_name", ""),
                last_name=lead.get("last_name", ""),
                company=lead.get("company", ""),
            )
            source = "hunter"

        if result.get("email"):
            update_lead_enrichment(lead["id"], result["email"], result.get("phone"), source)
            log(f"    -> email found via {source}")
            enriched += 1
        else:
            log(f"    -> not found")

        time.sleep(1)

    log(f"  Done. {enriched}/{len(leads)} leads enriched.")
    return enriched


# ── Stage 3 ───────────────────────────────────────────────────────────────────
def run_stage3(channel="email", test_email=None, test_phone=None, auto_send=None, log=print):
    """
    auto_send: override AUTO_SEND from settings if explicitly passed
               (lets the UI control send-or-draft without editing .env)
    """
    log("=" * 60)
    log(f"  STAGE 3 — Message Generation & Outreach ({channel.upper()})")
    log("=" * 60)

    from stage3_outreach.message_generator import generate_message
    from stage3_outreach.email_sender import send_email
    from stage3_outreach.whatsapp_sender import send_whatsapp

    do_send = AUTO_SEND if auto_send is None else auto_send

    leads = get_leads_for_outreach()
    if not leads:
        log("  No enriched leads ready for outreach.")
        return 0

    log(f"  Found {len(leads)} leads ready for outreach...")
    sent_count  = 0
    draft_count = 0

    for lead in leads:
        name = lead.get("full_name") or lead.get("first_name", "?")
        log(f"  Generating message for: {name} @ {lead.get('company', '?')}")

        try:
            msg = generate_message(lead, channel)
        except Exception as e:
            logger.error(f"Message generation error for {name}: {e}")
            log(f"    -> generation failed: {e}")
            continue

        msg_id = save_message(
            lead_id=lead["id"],
            channel=channel,
            subject=msg.get("subject", ""),
            body=msg.get("body", ""),
        )

        log(f"    -> message saved (id={msg_id})")
        if msg.get("subject"):
            log(f"    -> subject: {msg['subject']}")

        if do_send:
            if channel == "email":
                to_addr = test_email or lead.get("email", "")
                success = send_email(
                    to_address=to_addr,
                    subject=msg.get("subject", "Quick question"),
                    body=msg.get("body", ""),
                    msg_id=msg_id,
                )
            elif channel == "whatsapp":
                to_phone = test_phone or lead.get("phone", "")
                success = send_whatsapp(
                    phone_number=to_phone,
                    message=msg.get("body", ""),
                )
            else:
                success = False  # linkedin = manual send only

            if success:
                mark_message_sent(msg_id)
                sent_count += 1
                dest = test_email or test_phone or lead.get("email") or lead.get("phone") or "?"
                log(f"    -> sent to {dest}")
            else:
                mark_message_failed(msg_id)
                log(f"    -> send failed")
        else:
            draft_count += 1
            log(f"    -> saved as draft (AUTO_SEND=False)")

    summary = f"Sent: {sent_count}" if do_send else f"Drafts saved: {draft_count}"
    log(f"  Done. {summary}")
    return sent_count or draft_count


# ── CLI ────────────────────────────────────────────────────────────────────────
def main():
    parser = argparse.ArgumentParser(description="Outreach Automation Pipeline")
    parser.add_argument("--stage",      type=int, choices=[1, 2, 3])
    parser.add_argument("--segment",    type=str, default="CTO healthcare India")
    parser.add_argument("--limit",      type=int, default=10)
    parser.add_argument("--channel",    type=str, default="email",
                        choices=["email", "whatsapp", "linkedin"])
    parser.add_argument("--demo",       action="store_true")
    parser.add_argument("--test-email", type=str)
    parser.add_argument("--test-phone", type=str)
    parser.add_argument("--export",     type=str, choices=["csv", "excel"])
    args = parser.parse_args()

    if args.export:
        from utils.export import export_to_csv, export_to_excel
        export_to_csv() if args.export == "csv" else export_to_excel()
        sys.exit(0)

    init_db()
    try:
        from tracking.tracker import init_tracking_db
        init_tracking_db()
    except Exception:
        pass

    print("=" * 60)
    print("  OUTREACH AUTOMATION PIPELINE")
    print("=" * 60)
    print(f"  Segment   : {args.segment}")
    print(f"  Limit     : {args.limit}")
    print(f"  Channel   : {args.channel}")
    print(f"  Auto-send : {AUTO_SEND}")
    print(f"  Demo mode : {args.demo}")

    if args.stage == 1:
        run_stage1(args.segment, args.limit, args.demo)
    elif args.stage == 2:
        run_stage2()
    elif args.stage == 3:
        run_stage3(args.channel, args.test_email, args.test_phone)
    else:
        run_stage1(args.segment, args.limit, args.demo)
        run_stage2()
        run_stage3(args.channel, args.test_email, args.test_phone)

    print("=" * 60)
    print("  Pipeline complete.")
    print("=" * 60)


if __name__ == "__main__":
    main()
