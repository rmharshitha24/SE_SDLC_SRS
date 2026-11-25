import json
from datetime import datetime, timezone
from pathlib import Path

from kyc_assistant.models import AuditEvent


def append_event(path: Path, event: AuditEvent) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    record = event.model_dump(mode="json")
    record["timestamp"] = datetime.now(timezone.utc).isoformat()
    with path.open("a", encoding="utf-8") as stream:
        stream.write(json.dumps(record, ensure_ascii=False) + "\n")
