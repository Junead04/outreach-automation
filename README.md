# Outreach Automation System

A complete 3-stage lead generation and outreach pipeline — fully free to run at small scale.

## What It Does

1. **Stage 1** — Scrapes LinkedIn profiles based on your target segment
2. **Stage 2** — Enriches leads with email/phone via Apollo & Hunter APIs
3. **Stage 3** — Generates personalised messages with AI and sends via Email / WhatsApp

---

## Folder Structure

```
outreach-automation/
├── config/
│   └── settings.py          # All API keys and config in one place
├── database/
│   └── leads.db             # SQLite database (auto-created)
├── stage1_scraper/
│   └── linkedin_scraper.py  # LinkedIn scraping via Apify
├── stage2_enrichment/
│   ├── apollo_enricher.py   # Email/phone via Apollo.io API
│   └── hunter_enricher.py   # Email fallback via Hunter.io API
├── stage3_outreach/
│   ├── message_generator.py # AI message generation via Claude/OpenAI
│   ├── email_sender.py      # Send via Gmail SMTP
│   └── whatsapp_sender.py   # Send via Meta WhatsApp Cloud API
├── utils/
│   ├── database.py          # SQLite helpers
│   ├── logger.py            # Logging setup
│   └── export.py            # Export leads to CSV/Excel
├── main.py                  # Run the full pipeline
├── dashboard.py             # Simple CLI dashboard to view progress
└── requirements.txt         # All dependencies
```

---

## Quick Start

### 1. Install dependencies
```bash
cd outreach-automation
pip install -r requirements.txt
```

### 2. Add your API keys
Edit `config/settings.py` and fill in your keys (all have free tiers):

| Service | What For | Free Tier |
|---|---|---|
| Apify | LinkedIn scraping | $5 free credits |
| Apollo.io | Email + phone enrichment | Free plan available |
| Hunter.io | Email fallback | 25 searches/month |
| Anthropic / OpenAI | Message generation | Pay-as-you-go (very cheap) |
| Gmail | Sending emails | Free (150/day) |
| Meta WhatsApp API | Sending WhatsApp | 1000 conversations/month free |

### 3. Run the pipeline
```bash
# Full pipeline: scrape → enrich → generate messages → send
python main.py --segment "CTO healthcare India" --limit 50

# Run only stage 1 (scrape)
python main.py --stage 1 --segment "VP Sales SaaS" --limit 100

# Run only stage 2 (enrich existing leads)
python main.py --stage 2

# Run only stage 3 (generate + send messages)
python main.py --stage 3 --channel email

# View dashboard
python dashboard.py
```

---

## Notes

- LinkedIn scraping is done via Apify (respects rate limits, uses proxies)
- All leads are stored locally in SQLite — no cloud dependency
- Messages are never sent without your review unless you set `AUTO_SEND=True`
- Logs are written to `logs/pipeline.log`
