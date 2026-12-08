
import json

from src.audit_logger import AUDIT_LOG_PATH, log_audit_event


def main():
    log_audit_event(
        service="mcp",
        action="list_sources",
        team="general",
        outcome="success",
    )

    log_audit_event(
        service="api",
        action="ask",
        team="hr",
        outcome="success",
    )

    print("Audit log location:", AUDIT_LOG_PATH)
    print("\nRecorded audit events:\n")

    with open(AUDIT_LOG_PATH, "r", encoding="utf-8") as log_file:
        for line in log_file:
            event = json.loads(line)
            print(json.dumps(event, indent=2))


if __name__ == "__main__":
    main()
