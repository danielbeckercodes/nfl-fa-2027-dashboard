"""Thin client for ESPN's unofficial public JSON endpoints.

No auth, no key. Polite caching + a short timeout because these are
courtesy endpoints — not a contract.
"""

from __future__ import annotations

from functools import lru_cache
from typing import Optional

import requests

BASE = "https://site.api.espn.com/apis/site/v2/sports/football/nfl"
HEADSHOT = "https://a.espncdn.com/i/headshots/nfl/players/full/{espn_id}.png"
TIMEOUT = 6


@lru_cache(maxsize=2048)
def get_player_news(espn_id: int, limit: int = 5) -> list[dict]:
    """Return [{headline, link, published, description}] for a player."""
    if not espn_id:
        return []
    url = f"{BASE}/news"
    try:
        r = requests.get(
            url,
            params={"playerId": int(espn_id), "limit": limit},
            timeout=TIMEOUT,
        )
        r.raise_for_status()
    except requests.RequestException:
        return []

    items = r.json().get("articles", [])
    out = []
    for it in items[:limit]:
        out.append({
            "headline": it.get("headline") or it.get("title", ""),
            "link": (it.get("links", {}).get("web", {}) or {}).get("href", ""),
            "published": it.get("published", ""),
            "description": it.get("description", ""),
        })
    return out


def headshot_url(espn_id: Optional[int]) -> Optional[str]:
    if espn_id is None or (isinstance(espn_id, float) and espn_id != espn_id):
        return None
    try:
        return HEADSHOT.format(espn_id=int(espn_id))
    except (TypeError, ValueError):
        return None
