"""Independent read-only test assertions for newly recorded Schema 9 UNKNOWNs."""
import hashlib
import json
import re


def system_unknown_events(rows, oid, expected_reason=None):
    """Check the actual typed Schema 9 incident and original event chain."""
    incident = rows("SELECT source,reason,synthetic,recorded_at FROM unknown_incidents WHERE operation_id=?", (oid,))
    assert len(incident) == 1, incident
    source, reason, synthetic, at = incident[0]
    assert source == "SYSTEM" and synthetic == 0 and at > 0
    assert isinstance(reason, str) and re.fullmatch(r"[A-Za-z0-9_.-]{1,64}", reason), incident
    assert expected_reason is None or reason == expected_reason, incident
    marker = "UNKNOWN_PROVENANCE_V1:" + hashlib.sha256(json.dumps(
        ["boxweave-unknown-provenance-v1", oid, source, reason, False, at],
        separators=(",", ":"), ensure_ascii=True).encode()).hexdigest()
    events = rows("SELECT at,safe_detail FROM operation_events WHERE operation_id=? AND state='UNKNOWN' ORDER BY seq", (oid,))
    assert len(events) == 2 and events[0] == (at, marker) and events[1][0] == at, events
    if expected_reason is not None:
        assert events[1][1] == expected_reason, events
    return [detail for _, detail in events], {"unknown_source":source,"unknown_reason":reason,"synthetic":False}
