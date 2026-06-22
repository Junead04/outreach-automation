# TRACKING SETUP GUIDE
# Complete step-by-step guide for automatic email, WhatsApp, and LinkedIn tracking

## ════════════════════════════════════════
## WHAT GETS TRACKED AUTOMATICALLY
## ════════════════════════════════════════

EMAIL:
  ✅ Opened    — tracking pixel loads when recipient opens email
  ✅ Replied   — Gmail API checks inbox every 5 minutes for replies

WHATSAPP:
  ✅ Delivered — Meta sends webhook when message is delivered
  ✅ Read      — Meta sends webhook when recipient reads message
  ✅ Replied   — Meta sends webhook when recipient replies

LINKEDIN:
  ⚠️  Manual only — LinkedIn doesn't allow webhooks on free accounts
  ✅ You can manually mark as opened/replied in the dashboard

## ════════════════════════════════════════
## STEP 1 — Install packages
## ════════════════════════════════════════

pip install pyngrok google-auth-oauthlib google-auth-httplib2 google-api-python-client

## ════════════════════════════════════════
## STEP 2 — Get ngrok auth token (FREE)
## ════════════════════════════════════════

1. Go to: https://ngrok.com
2. Sign up free (no credit card)
3. Go to: https://dashboard.ngrok.com/get-started/your-authtoken
4. Copy your auth token
5. Add to your .env file:
   NGROK_AUTH_TOKEN=your_token_here

Free ngrok: 1 tunnel, URL changes every restart — good enough for testing.

## ════════════════════════════════════════
## STEP 3 — Set up Gmail API (for reply tracking)
## ════════════════════════════════════════

1. Go to: https://console.cloud.google.com
2. Create a new project (name it "Outreach Tracking")
3. Click "Enable APIs and Services"
4. Search for "Gmail API" and enable it
5. Go to "Credentials" → "Create Credentials" → "OAuth 2.0 Client ID"
6. Application type: "Desktop app"
7. Name: "Outreach Automation"
8. Click Create → Download JSON
9. Rename the downloaded file to: credentials.json
10. Move it to: outreach-automation/tracking/credentials.json

Then run the one-time auth setup:
   python tracking/gmail_auth.py

A browser window will open → login with your Gmail → allow permissions.
This creates tracking/token.json — never delete this file.

## ════════════════════════════════════════
## STEP 4 — Set up WhatsApp webhook
## ════════════════════════════════════════

1. Start the tracking server first (Step 6 below)
2. Copy your ngrok public URL (shown in terminal)
3. Go to: https://developers.facebook.com/apps
4. Your app → WhatsApp → Configuration
5. Under "Webhooks":
   - Callback URL: https://your-ngrok-url.ngrok.io/webhook/whatsapp
   - Verify token:  outreach_webhook_token_123
6. Click "Verify and Save"
7. Subscribe to these fields:
   - messages
   - message_deliveries
   - message_reads

Done! WhatsApp will now send delivery, read, and reply events to your server.

## ════════════════════════════════════════
## STEP 5 — Add to .env file
## ════════════════════════════════════════

Add these lines to your .env file:

NGROK_AUTH_TOKEN=your_ngrok_token_here
WHATSAPP_WEBHOOK_TOKEN=outreach_webhook_token_123

## ════════════════════════════════════════
## STEP 6 — Run everything
## ════════════════════════════════════════

Open 3 terminal windows:

TERMINAL 1 — Tracking server (MUST run first):
   python tracking/tracking_server.py

   This will print:
   ✅ Public URL: https://xxxx.ngrok.io
   ✅ Gmail reply poller started
   Copy the public URL — you need it for WhatsApp webhook setup.

TERMINAL 2 — Main pipeline:
   python main.py --segment "CEO fintech India" --limit 5

TERMINAL 3 — Streamlit UI:
   streamlit run streamlit_app.py

## ════════════════════════════════════════
## STEP 7 — Test email tracking
## ════════════════════════════════════════

1. Update leads to your own email:
   python update_leads.py

2. Run full pipeline:
   python main.py --stage 3 --channel email

3. Check your Gmail — you'll receive the emails
4. OPEN the email in Gmail (don't just preview)
5. Wait 10-30 seconds
6. Refresh Streamlit dashboard → email shows as "Opened" automatically!

7. Reply to the email in Gmail
8. Wait up to 5 minutes (poller interval)
9. Refresh dashboard → shows "Replied" automatically!

## ════════════════════════════════════════
## STEP 8 — Test WhatsApp tracking
## ════════════════════════════════════════

1. Update leads to your phone:
   python update_leads.py

2. Run WhatsApp pipeline:
   python main.py --stage 3 --channel whatsapp

3. Check your phone — WhatsApp message arrives
4. Message delivered → dashboard auto-shows "Delivered"
5. Open the message → dashboard auto-shows "Read"
6. Reply to the message → dashboard auto-shows "Replied"

## ════════════════════════════════════════
## LINKEDIN — Manual tracking only
## ════════════════════════════════════════

LinkedIn does not provide webhooks for message events on free accounts.
Options:
  1. Mark manually in dashboard (Open message → Mark as Opened/Replied)
  2. Use LinkedIn Sales Navigator API ($$$) for automated tracking
  3. Use PhantomBuster to check message status

For demo purposes, manual marking is fine.

## ════════════════════════════════════════
## TROUBLESHOOTING
## ════════════════════════════════════════

Email pixel not working:
  - Make sure tracking_server.py is running
  - Make sure ngrok tunnel is active
  - Gmail sometimes blocks tracking pixels — try with Outlook or Yahoo

Gmail API not working:
  - Run: python tracking/gmail_auth.py again
  - Delete tracking/token.json and re-authenticate

WhatsApp webhook not verifying:
  - Check the verify token matches WHATSAPP_WEBHOOK_TOKEN in .env
  - Make sure tracking_server.py is running
  - Make sure ngrok URL is correct (it changes every restart on free plan)

ngrok URL keeps changing:
  - Free ngrok changes URL every restart
  - After each restart, update WhatsApp webhook URL in Meta Developer Portal
  - OR upgrade to ngrok paid plan ($8/month) for fixed URL
