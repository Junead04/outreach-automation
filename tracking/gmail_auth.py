"""
tracking/gmail_auth.py
========================
One-time Gmail OAuth setup.
Run once: python tracking/gmail_auth.py
This creates token.json which is used for Gmail API access.
"""

import os
import json
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from google.auth.transport.requests import Request

SCOPES = [
    "https://www.googleapis.com/auth/gmail.readonly",
    "https://www.googleapis.com/auth/gmail.send",
]

TOKEN_PATH       = "tracking/token.json"
CREDENTIALS_PATH = "tracking/credentials.json"


def get_gmail_service():
    """Get authenticated Gmail service. Auto-refreshes token."""
    from googleapiclient.discovery import build

    creds = None

    if os.path.exists(TOKEN_PATH):
        creds = Credentials.from_authorized_user_file(TOKEN_PATH, SCOPES)

    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            if not os.path.exists(CREDENTIALS_PATH):
                print(f"\nERROR: {CREDENTIALS_PATH} not found.")
                print("Follow the setup guide to create Gmail OAuth credentials.")
                return None
            flow = InstalledAppFlow.from_client_secrets_file(CREDENTIALS_PATH, SCOPES)
            creds = flow.run_local_server(port=0)

        with open(TOKEN_PATH, "w") as f:
            f.write(creds.to_json())
        print(f"Token saved to {TOKEN_PATH}")

    return build("gmail", "v1", credentials=creds)


if __name__ == "__main__":
    print("Setting up Gmail OAuth...")
    service = get_gmail_service()
    if service:
        profile = service.users().getProfile(userId="me").execute()
        print(f"\nGmail connected: {profile['emailAddress']}")
        print("Setup complete! You can now run the tracking server.")
    else:
        print("Setup failed. Check credentials.json")
