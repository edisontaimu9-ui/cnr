"""Account email through the Gmail API, the same sender setup the old API used."""

import base64
import json
import logging
import urllib.error
import urllib.parse
import urllib.request
from email.message import EmailMessage

from cnr_api.core.config import settings
from cnr_api.core.notify import notify

log = logging.getLogger(__name__)
TOKEN_URL = "https://oauth2.googleapis.com/token"
SEND_URL = "https://gmail.googleapis.com/gmail/v1/users/me/messages/send"


def configured():
    return all((settings.gmail_client_id, settings.gmail_client_secret,
                settings.gmail_refresh_token, settings.gmail_sender))


def message(to, subject, text):
    mail = EmailMessage()
    mail["From"] = f"Chakudya Nutrition Registry <{settings.gmail_sender}>"
    mail["To"] = to
    mail["Reply-To"] = settings.gmail_sender
    mail["Subject"] = subject
    mail.set_content(text)
    return mail


def _post(url, data, headers):
    request = urllib.request.Request(url, data=data, headers=headers)
    with urllib.request.urlopen(request, timeout=10) as response:
        return json.load(response)


def send(to, subject, text, kind="account link"):
    """True if Gmail accepted it. Failures are logged without the text, which holds a link, and
    told on Telegram once per reason every six hours, so an expired sign-in is noticed."""
    stage = "sign-in"
    try:
        form = urllib.parse.urlencode({
            "client_id": settings.gmail_client_id,
            "client_secret": settings.gmail_client_secret,
            "refresh_token": settings.gmail_refresh_token,
            "grant_type": "refresh_token"}).encode()
        token = _post(TOKEN_URL, form,
                      {"Content-Type": "application/x-www-form-urlencoded"})["access_token"]
        stage = "sending"
        raw = base64.urlsafe_b64encode(message(to, subject, text).as_bytes()).decode()
        _post(SEND_URL, json.dumps({"raw": raw}).encode(),
              {"Authorization": f"Bearer {token}", "Content-Type": "application/json"})
    except (OSError, ValueError, KeyError) as error:
        log.exception("email was not sent (%s)", kind)
        code = f"HTTP {error.code}" if isinstance(error, urllib.error.HTTPError) else "no answer"
        reason = f"Gmail {stage}: {code}"
        notify("email.failed", {"kind": kind, "reason": reason}, f"email.failed:{reason}",
               6 * 3600)
        return False
    return True
