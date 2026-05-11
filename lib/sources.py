"""Single source of truth for data-source metadata.

Every dashboard section pulls its `badge`, `label`, and `why` from here so the
provenance + agency-relevance framing stays consistent across tabs.
"""

SOURCES = {
    "rosters": {
        "badge": "🟢",
        "label": "nflverse · rosters",
        "url": "https://github.com/nflverse/nflverse-data/releases/tag/rosters",
        "why": "Identity layer — name, team, position, age, headshot. The join key for every other dataset.",
    },
    "contracts": {
        "badge": "🟠",
        "label": "OverTheCap (via nflverse)",
        "url": "https://overthecap.com/",
        "why": "Source of truth for contract terms (APY, guarantees, end year). Drives FA class membership and recent comparable deals.",
    },
    "weekly": {
        "badge": "🔵",
        "label": "nflverse · weekly + seasonal",
        "url": "https://github.com/nflverse/nflverse-data/releases/tag/player_stats",
        "why": "Production layer. Position-specific stats agents lead negotiations with.",
    },
    "snaps": {
        "badge": "🟣",
        "label": "nflverse · snap counts",
        "url": "https://github.com/nflverse/nflverse-data/releases/tag/snap_counts",
        "why": "Workload share. A 90% snap player is in a different conversation than a 40% rotational piece.",
    },
    "injuries": {
        "badge": "🩹",
        "label": "nflverse · injuries",
        "url": "https://github.com/nflverse/nflverse-data/releases/tag/injuries",
        "why": "Health risk profile. Drives guaranteed money asks and contract length.",
    },
    "ngs": {
        "badge": "🎯",
        "label": "nflverse · NextGen Stats",
        "url": "https://nextgenstats.nfl.com/",
        "why": "Modern, agent-friendly talking points (separation, CPOE, time-to-throw) the player's camp can lead with.",
    },
    "combine": {
        "badge": "🏈",
        "label": "nflverse · combine + draft",
        "url": "https://github.com/nflverse/nflverse-data/releases/tag/combine",
        "why": "Pedigree anchor. A first-round CB hits FA differently than a UDFA.",
    },
    "cap": {
        "badge": "💰",
        "label": "Team cap (computed)",
        "url": "https://overthecap.com/salary-cap-space",
        "why": "Realistic landing-spot list. Cap room defines who can actually pay.",
    },
    "espn": {
        "badge": "📰",
        "label": "ESPN (unofficial JSON)",
        "url": "https://site.api.espn.com/",
        "why": "Narrative layer. The story a beat reporter is already telling about the player.",
    },
    "paid_pff": {
        "badge": "⚪",
        "label": "PFF grades (paid — not connected)",
        "url": "https://www.pff.com/",
        "why": "Position-adjusted player grades. The first thing every front office references.",
    },
}


def chip(source_key: str) -> str:
    """Return a short markdown chip like '🟠 OverTheCap (via nflverse)'."""
    s = SOURCES.get(source_key)
    if not s:
        return f"`?{source_key}?`"
    return f"{s['badge']} {s['label']}"


def caption(source_key: str) -> str:
    """Return source chip + why-it-matters as a one-liner caption."""
    s = SOURCES.get(source_key)
    if not s:
        return f"`?{source_key}?`"
    return f"**Source:** {s['badge']} {s['label']} — *{s['why']}*"
