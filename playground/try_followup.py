"""Write one follow-up for a made-up contact. Costs one model call and sends nothing."""

from collins_followup.ai_writer import load_profile, write_followup
from collins_followup.models import Contact

contact = Contact(
    name="Ada Example",
    stage="qualified_lead",
    notes="Asked about a sales system in November but never booked a call",
)
draft = write_followup(contact, [], load_profile(), step=0, total=4)
print(f"Subject: {draft.subject}\n\n{draft.body}")
