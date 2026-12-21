"""The worker: reads replies, then sends due follow-ups, on a fixed interval.

Run with: python -m collins_followup.worker
"""

import logging
import time

from .config import get_settings
from .crm import CRMStore, get_store
from .inbox import handle_message
from .mailbox import Mailbox, open_mailbox
from .scheduler import run_due_followups

logger = logging.getLogger("worker")


def run_once(store: CRMStore, mailbox: Mailbox) -> dict[str, int]:
    """One pass. Replies come first, so nobody who just answered gets a nudge."""
    replies = failed = 0
    for mail_id in mailbox.list_new():
        try:
            if handle_message(store, mailbox, mail_id) is not None:
                replies += 1
        except Exception:
            # One bad email must not stop the others.
            logger.exception("Failed to process %s", mail_id)
            failed += 1
    if failed:
        # An unread message could be a reply from someone who is due. Try again next pass.
        logger.warning("Holding follow-ups, because %s messages failed", failed)
        return {"messages": replies, "sent": 0, "failed": failed}
    return {"messages": replies, **run_due_followups(store, mailbox)}


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    settings = get_settings()
    problems = [] if settings.demo_mode else settings.live_mode_problems()
    if problems:
        raise SystemExit("Not ready to send real email: " + "; ".join(problems))
    mode = "demo mode, nothing is sent" if settings.demo_mode else "LIVE, sending real email"
    logger.info("Every %s seconds (%s)", settings.poll_interval_seconds, mode)
    while True:
        try:
            counts = run_once(get_store(), open_mailbox(settings))
            if any(counts.values()):
                logger.info("Pass done: %s", counts)
        except Exception:
            logger.exception("Pass failed")
        time.sleep(settings.poll_interval_seconds)


if __name__ == "__main__":
    main()
