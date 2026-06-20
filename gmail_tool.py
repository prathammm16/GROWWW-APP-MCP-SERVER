"""Gmail tool — create an email draft."""

import base64
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

from googleapiclient.discovery import build

from auth import get_credentials


def create_email_draft(
    to: str,
    subject: str,
    body: str,
    html_body: str | None = None,
) -> dict:
    """Create a Gmail draft with plain-text and optional HTML body."""
    plain = (body or "").strip()
    html = (html_body or "").strip()
    if not plain and not html:
        raise ValueError("Email body is empty")

    creds = get_credentials()
    service = build("gmail", "v1", credentials=creds)

    if html:
        message = MIMEMultipart("alternative")
        message.attach(MIMEText(plain or html, "plain", "utf-8"))
        message.attach(MIMEText(html, "html", "utf-8"))
    else:
        message = MIMEText(plain, "plain", "utf-8")

    message["to"] = to
    message["subject"] = subject

    raw = base64.urlsafe_b64encode(message.as_bytes()).decode("utf-8")

    return (
        service.users()
        .drafts()
        .create(userId="me", body={"message": {"raw": raw}})
        .execute()
    )
