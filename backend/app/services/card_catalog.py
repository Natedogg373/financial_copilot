"""Load the bundled card catalog for wallet matching (mirrors frontend ids)."""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

_CATALOG_PATH = Path(__file__).resolve().parent.parent / "data" / "card_catalog.json"


@lru_cache(maxsize=1)
def load_card_catalog() -> list[dict]:
    """
    Return catalog cards with stable ids (1-based index into JSON array),
    matching the frontend catalog loader.
    """
    raw = json.loads(_CATALOG_PATH.read_text(encoding="utf-8"))
    cards = []
    for index, entry in enumerate(raw.get("cards") or []):
        cards.append(
            {
                "id": index + 1,
                "name": entry.get("name") or "",
                "provider": entry.get("provider") or "",
            }
        )
    return cards
