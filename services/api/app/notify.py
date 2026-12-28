"""Emails Umesh when a visitor sends an enquiry, through Resend.

Resend is a service that sends emails for apps: we post the email to its web
address and it delivers it. Three settings, never in code, switch this on:

    RESEND_API_KEY       the key that lets the API use Umesh's Resend account
    ENQUIRY_EMAIL_FROM   the sender, an address on a domain verified in Resend
    ENQUIRY_EMAIL_TO     the inbox that receives the enquiries

While any of them is missing, no email is sent and a warning is logged.

The email goes out after the enquiry is saved and the visitor has their answer,
so a slow or failing Resend never loses an enquiry or shows the visitor an error.
"""

import logging
import os
import re

import httpx

logger = logging.getLogger("duo.api")

RESEND_URL = "https://api.resend.com/emails"
SETTINGS = ["RESEND_API_KEY", "ENQUIRY_EMAIL_FROM", "ENQUIRY_EMAIL_TO"]
# How long to wait for Resend before giving up (seconds).
TIMEOUT = 10
MAX_SUBJECT = 150


def _one_line(text: str) -> str:
    """Turn line breaks and repeated spaces into single spaces (a subject is one line)."""
    return " ".join(text.split())


def build_email(kind: str, enquiry_id: str, item: str, visitor: dict, body: dict) -> dict:
    """The email's subject, text and reply-to, as plain text so nothing in it can run."""
    name = " ".join(filter(None, [visitor["first_name"], visitor["last_name"]]))
    lines = [
        f"New {kind} enquiry on Duo",
        "",
        f"About: {item}",
    ]
    if kind == "masterclass":
        lines.append(f"Type: {body['selectedType']}")
    lines += [
        f"From: {name or '(no name given)'}",
        f"Email: {visitor['email']}",
        f"Phone: {visitor['phone_number'] or '(not given)'}",
        "",
        f"Subject: {body['subject']}",
        "",
        body["message"],
        "",
        f"Enquiry ID: {enquiry_id}",
    ]
    email = {
        "subject": _one_line(f"New {kind} enquiry: {body['subject']}")[:MAX_SUBJECT],
        "text": "\n".join(lines),
    }
    # Sign-up accepts any text as an email, as Express does. Resend could refuse
    # the whole email over a bad reply-to, so it is left out unless it looks right.
    if re.fullmatch(r"[^\s@<>,;]+@[^\s@<>,;]+\.[^\s@<>,;]+", visitor["email"]):
        email["reply_to"] = visitor["email"]
    return email


def send_email(email: dict, enquiry_id: str) -> None:
    """Send one email through Resend. Problems are logged, never raised."""
    # strip() removes spaces and line breaks from both ends. One pasted after the
    # key would make httpx refuse the request and write the whole key in the log.
    settings = {name: os.environ.get(name, "").strip() for name in SETTINGS}
    missing = [name for name, value in settings.items() if not value]
    if missing:
        logger.warning("No email for enquiry %s: %s not set", enquiry_id, ", ".join(missing))
        return
    try:
        response = httpx.post(
            RESEND_URL,
            headers={
                "Authorization": f"Bearer {settings['RESEND_API_KEY']}",
                "User-Agent": "duo-api/0.1",  # Resend refuses requests without one
            },
            json={
                "from": settings["ENQUIRY_EMAIL_FROM"],
                "to": [settings["ENQUIRY_EMAIL_TO"]],
                **email,
            },
            timeout=TIMEOUT,
        )
        response.raise_for_status()  # an error answer (4xx or 5xx) counts as a failure
    except Exception:
        # The enquiry is already saved; this line says which one to look up.
        logger.exception("Email for enquiry %s was not sent", enquiry_id)
