
import json
import os
from datetime import datetime, timezone
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent.parent
AUDIT_LOG_PATH = PROJECT_ROOT / "data" / "audit.log"


def log_audit_event(
    service: str,
    action: str,
    team: str,
    outcome: str,
) -> None:
    """
    Record a security audit event.

    Only safe metadata is recorded.
    Never pass API keys, questions, or document content here.
    """

    event = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "service": service,
        "action": action,
        "team": team,
        "outcome": outcome,
    }

    try:
        AUDIT_LOG_PATH.parent.mkdir(parents=True, exist_ok=True)

        # Create the log file with owner-only permissions.
        file_descriptor = os.open(
            AUDIT_LOG_PATH,
            os.O_WRONLY | os.O_CREAT | os.O_APPEND,
            0o600,
        )

        with os.fdopen(file_descriptor, "a", encoding="utf-8") as log_file:
            log_file.write(json.dumps(event) + "\n")

    except OSError as error:
        # Do not expose sensitive information in error messages.
        print(f"Audit logging failed: {type(error).__name__}")
