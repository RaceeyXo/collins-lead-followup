"""Check the Gmail login. Reads the newest message and sends nothing."""

from collins_followup.config import get_settings
from collins_followup.gmail import GmailMailbox

mailbox = GmailMailbox(get_settings())
print("Connected as", mailbox.address)
new = mailbox.list_new()
print(len(new), "new messages in the last 30 days")
if new:
    mail = mailbox.get(new[-1])
    print("Newest:", mail.from_address, "|", mail.subject)
