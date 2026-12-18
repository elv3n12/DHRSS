"""État de lecture fourni par la commande locale Soloist."""
import json


def parse(audio, payload):
    obj = json.loads(payload)
    audio.item = (obj.get("item") or {}) if obj.get("is_active") else {}
    if not obj.get("is_active"):
        return "idle", 0
    status = obj.get("status")
    return (status if status in ("playing", "buffering") else "paused",
            int((obj.get("position") or {}).get("position_ms") or 0))
