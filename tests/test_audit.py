import json
from pathlib import Path

from kelid.audit import AuditTrail


def test_audit_rejects_untrusted_action_text_and_never_logs_secret_values(tmp_path: Path):
    trail = AuditTrail(tmp_path)
    secret = "THIS-IS-A-SECRET-PASSWORD-DO-NOT-LOG"
    trail.record(action=f"api.{secret}", section="../../secrets", control_id=secret,
                 account_uuid="safe-id", session_id="A" * 32)
    event = json.loads((Path(tmp_path) / "activity.jsonl").read_text("utf-8"))
    assert event["operation"] == "ui.other"
    assert event["section"] == "system"
    assert event["control"] is None
    assert secret not in json.dumps(event)
    assert event["session"] != "A" * 32
