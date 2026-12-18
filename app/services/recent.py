"""Recent Blueprint snippets, stored as JSON in QSettings."""
import hashlib
import json

MAX_RECENT = 10
KEY = "recent"


def load(settings) -> list:
    try:
        return json.loads(settings.value(KEY, "[]"))
    except (TypeError, ValueError):
        return []


def add(settings, text: str) -> list:
    text = text.strip()
    if not text:
        return load(settings)
    h = hashlib.sha1(text.encode()).hexdigest()
    items = [i for i in load(settings) if i["hash"] != h]
    items.insert(0, {"hash": h, "label": " ".join(text.split())[:200], "text": text})
    items = items[:MAX_RECENT]
    settings.setValue(KEY, json.dumps(items))
    return items
