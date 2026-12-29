# Adapted from exact GHoT LivenessField._classify. Recent observation is not proof of a mounted drive.
from typing import Any
class ObservationAge:
    awake_ttl_seconds=15.0
    depart_after_seconds=60.0
    def _classify(self, entry: dict[str, Any], at: float) -> str:
        quarantine_until = entry.get("quarantine_until_epoch")
        if isinstance(quarantine_until, (int, float)) and at < quarantine_until:
            return "quarantined"

        last_seen = entry.get("last_seen_epoch")
        if not isinstance(last_seen, (int, float)):
            return "departed"

        age = max(0.0, at - float(last_seen))
        if age <= self.awake_ttl_seconds:
            return "awake"
        if age <= self.depart_after_seconds:
            return "stale"
        return "departed"
