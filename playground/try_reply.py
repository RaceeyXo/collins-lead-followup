"""Send a made-up reply straight to decide() and print the decision. Sends no email."""

import sys

from evals.run_evals import run_pipeline

reply = " ".join(sys.argv[1:]) or "Sounds interesting. Who is this for exactly?"
print(run_pipeline(reply).model_dump_json(indent=2))
