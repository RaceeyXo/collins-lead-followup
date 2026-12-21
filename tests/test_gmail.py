import base64

from collins_followup.gmail import build_email, html_to_text, parse_message
from collins_followup.mailbox import ThreadRef


def part(mime, text, **extra):
    data = base64.urlsafe_b64encode(text.encode()).decode()
    return {"mimeType": mime, "body": {"data": data}, **extra}


def message(*parts, **headers):
    listed = [{"name": k.replace("_", "-"), "value": v} for k, v in headers.items()]
    return {
        "id": "m1",
        "threadId": "t1",
        "internalDate": "1766340000000",
        "labelIds": ["INBOX"],
        "payload": {"mimeType": "multipart/mixed", "headers": listed, "parts": list(parts)},
    }


def test_parse_message():
    inline = [{"name": "Content-Disposition", "value": "inline; filename=logo.png"}]
    mail = parse_message(
        message(
            part("text/plain", "Héllo"),
            part("text/html", "<p>no</p>"),
            {"mimeType": "image/png", "filename": "logo.png", "body": {}, "headers": inline},
            From="Ada <ADA@Example.com>",
            Subject="Re: Hi",
            Message_ID="<1@x>",
        )
    )
    assert (mail.from_address, mail.body, mail.rfc_id) == ("ada@example.com", "Héllo", "<1@x>")
    assert mail.received_at.year == 2025 and not mail.has_attachments and not mail.sent_by_us


def test_real_attachment_counts():
    pdf = {"mimeType": "application/pdf", "filename": "a.pdf", "body": {"attachmentId": "1"}}
    assert parse_message(message(part("text/plain", "x"), pdf)).has_attachments


def test_html_only_mail_drops_the_quote():
    html = "<style>p{}</style><p>Yes,<br>call me</p><blockquote>unsubscribe</blockquote>"
    assert html_to_text(html) == "Yes,\ncall me"


def test_build_email_threads_and_keeps_headers_safe():
    thread = ThreadRef("t1", ["<1@x>", "<2@x>"], "Hi")
    email = build_email("ada@example.com", "Re: Hi\r\nBcc: x@evil.example", "Body", thread)
    assert email["Bcc"] is None and "\n" not in email["Subject"]
    assert email["In-Reply-To"] == "<2@x>" and email["References"] == "<1@x> <2@x>"
