"""Gmail client: lists new mail, reads a message, adds labels, and sends in a thread."""

import base64
import logging
from datetime import UTC, datetime
from email.message import EmailMessage
from email.utils import parseaddr
from html.parser import HTMLParser

from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

from .config import Settings
from .mailbox import InboundMail, SentMail, ThreadRef

logger = logging.getLogger(__name__)

SCOPES = ["https://www.googleapis.com/auth/gmail.modify"]
PROCESSED_LABEL = "ai-processed"
OWNER_LABEL = "needs-human"
# Only recent mail, so the first run does not walk through years of an existing inbox.
NEW_MAIL_QUERY = f"in:inbox newer_than:30d -label:{PROCESSED_LABEL}"


class GmailMailbox:
    def __init__(self, settings: Settings) -> None:
        creds = Credentials(
            token=None,
            refresh_token=settings.google_refresh_token,
            token_uri="https://oauth2.googleapis.com/token",
            client_id=settings.google_client_id,
            client_secret=settings.google_client_secret,
            scopes=SCOPES,
        )
        self.users = build("gmail", "v1", credentials=creds, cache_discovery=False).users()
        self.address = self.users.getProfile(userId="me").execute()["emailAddress"]
        self.label_ids = self._ensure_labels()

    def _ensure_labels(self) -> dict[str, str]:
        labels = self.users.labels().list(userId="me").execute().get("labels", [])
        ids = {label["name"]: label["id"] for label in labels}
        for name in (PROCESSED_LABEL, OWNER_LABEL):
            if name not in ids:
                label = self.users.labels().create(userId="me", body={"name": name}).execute()
                ids[name] = label["id"]
        return ids

    def list_new(self) -> list[str]:
        """Every new message, not just the first page: a missed reply would get a nudge."""
        ids: list[str] = []
        request = self.users.messages().list(userId="me", q=NEW_MAIL_QUERY, maxResults=100)
        while request is not None:
            response = request.execute()
            ids += [message["id"] for message in response.get("messages", [])]
            request = self.users.messages().list_next(request, response)
        return ids[::-1]  # oldest first

    def get(self, mail_id: str) -> InboundMail:
        message = self.users.messages().get(userId="me", id=mail_id, format="full").execute()
        return parse_message(message)

    def mark_processed(self, mail_id: str) -> None:
        self._add_label(mail_id, PROCESSED_LABEL)

    def flag_for_owner(self, mail_id: str) -> None:
        self._add_label(mail_id, OWNER_LABEL)

    def _add_label(self, mail_id: str, name: str) -> None:
        self.users.messages().modify(
            userId="me", id=mail_id, body={"addLabelIds": [self.label_ids[name]]}
        ).execute()

    def send(self, to: str, subject: str, body: str, thread: ThreadRef | None = None) -> SentMail:
        email = build_email(to, subject, body, thread)
        request = {"raw": base64.urlsafe_b64encode(email.as_bytes()).decode()}
        if thread:
            request["threadId"] = thread.thread_id
        sent = self.users.messages().send(userId="me", body=request).execute()
        return SentMail(sent["id"], sent["threadId"], self._message_id_header(sent["id"]))

    def _message_id_header(self, mail_id: str) -> str | None:
        """Gmail picks the Message-ID, and later emails need it to join the thread."""
        try:
            message = (
                self.users.messages()
                .get(userId="me", id=mail_id, format="metadata", metadataHeaders=["Message-ID"])
                .execute()
            )
        except (HttpError, OSError):
            # The email is out. Failing here would make the caller treat it as not sent.
            logger.warning("Sent %s, but could not read its Message-ID", mail_id, exc_info=True)
            return None
        return get_headers(message).get("message-id")


def build_email(to: str, subject: str, body: str, thread: ThreadRef | None) -> EmailMessage:
    email = EmailMessage()
    email["To"] = to
    # A header cannot hold line breaks, and a subject can come from someone else's email.
    email["Subject"] = " ".join(subject.split())
    if thread and thread.references:
        email["In-Reply-To"] = thread.references[-1]
        email["References"] = " ".join(thread.references)
    email.set_content(body)
    return email


def parse_message(message: dict) -> InboundMail:
    headers = get_headers(message)
    return InboundMail(
        id=message["id"],
        thread_id=message["threadId"],
        rfc_id=headers.get("message-id"),
        from_address=parseaddr(headers.get("from", ""))[1].lower(),
        subject=headers.get("subject", ""),
        body=get_body(message),
        received_at=datetime.fromtimestamp(int(message["internalDate"]) / 1000, UTC),
        headers=headers,
        sent_by_us="SENT" in message.get("labelIds", []),
        has_attachments=_has_attachments(message["payload"]),
    )


def get_headers(message: dict) -> dict[str, str]:
    return {h["name"].lower(): h["value"] for h in message["payload"].get("headers", [])}


def get_body(message: dict) -> str:
    payload = message["payload"]
    if text := _find_part(payload, "text/plain"):
        return text
    if html := _find_part(payload, "text/html"):
        return html_to_text(html)
    return message.get("snippet", "")


def _find_part(part: dict, mime_type: str) -> str:
    data = part.get("body", {}).get("data")
    if part.get("mimeType") == mime_type and data and not part.get("filename"):
        return base64.urlsafe_b64decode(data).decode("utf-8", errors="replace")
    for child in part.get("parts", []):
        if text := _find_part(child, mime_type):
            return text
    return ""


def _has_attachments(part: dict) -> bool:
    """True for real attachments. Logos in a signature are inline and do not count."""
    headers = {h["name"].lower(): h["value"].lower() for h in part.get("headers", [])}
    inline = headers.get("content-disposition", "").startswith("inline")
    if part.get("filename") and not inline:
        return True
    return any(_has_attachments(child) for child in part.get("parts", []))


class _TextExtractor(HTMLParser):
    SKIPPED = frozenset({"style", "script", "head", "blockquote"})  # blockquote holds quoted mail
    BREAKS = frozenset({"br", "p", "div", "li", "tr"})

    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []
        self.skipping = 0

    def handle_starttag(self, tag, attrs):
        if tag in self.SKIPPED:
            self.skipping += 1
        elif tag in self.BREAKS:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in self.SKIPPED and self.skipping:
            self.skipping -= 1

    def handle_data(self, data):
        if not self.skipping:
            self.parts.append(data)


def html_to_text(html: str) -> str:
    extractor = _TextExtractor()
    extractor.feed(html)
    lines = (" ".join(line.split()) for line in "".join(extractor.parts).splitlines())
    return "\n".join(line for line in lines if line)
