"""One-shot fetcher: downloads nflverse parquet snapshots into ./data/.

Run with:  python fetch_data.py

No API keys needed. Each dataset is downloaded from the nflverse-data
GitHub release that nfl_data_py wraps under the hood.
"""

from __future__ import annotations

import io
import sys
import time
from pathlib import Path

import pandas as pd
import requests

DATA_DIR = Path(__file__).parent / "data"
DATA_DIR.mkdir(exist_ok=True)

BASE = "https://github.com/nflverse/nflverse-data/releases/download"

# Seasons we care about for the 2027 FA workup.
# 2025 = last completed season.  2026 = current league year (preseason rosters).
RECENT_YEARS = [2023, 2024, 2025]
ROSTER_YEARS = [2025, 2026]


def _download_parquet(url: str) -> pd.DataFrame:
    r = requests.get(url, timeout=60)
    r.raise_for_status()
    return pd.read_parquet(io.BytesIO(r.content))


def _save(df: pd.DataFrame, name: str, source_label: str) -> None:
    path = DATA_DIR / f"{name}.parquet"
    df.to_parquet(path, index=False)
    print(f"  ✓ {name:30s} {len(df):>8,} rows   ({source_label})")


def fetch_rosters() -> None:
    print("→ rosters")
    frames = []
    for y in ROSTER_YEARS:
        url = f"{BASE}/rosters/roster_{y}.parquet"
        try:
            df = _download_parquet(url)
            df["season"] = y
            frames.append(df)
        except requests.HTTPError as e:
            print(f"    ! skip {y}: {e}")
    out = pd.concat(frames, ignore_index=True)
    _save(out, "rosters", "nflverse · rosters")


def fetch_contracts() -> None:
    print("→ contracts (OverTheCap via nflverse)")
    url = f"{BASE}/contracts/historical_contracts.parquet"
    df = _download_parquet(url)
    _save(df, "contracts", "OverTheCap via nflverse")


def fetch_stats_weekly() -> None:
    print("→ stats_player_week")
    frames = []
    for y in RECENT_YEARS:
        url = f"{BASE}/stats_player/stats_player_week_{y}.parquet"
        try:
            frames.append(_download_parquet(url))
        except requests.HTTPError as e:
            print(f"    ! skip {y}: {e}")
    out = pd.concat(frames, ignore_index=True)
    _save(out, "stats_player_week", "nflverse · stats_player")


def fetch_snap_counts() -> None:
    print("→ snap_counts")
    frames = []
    for y in RECENT_YEARS:
        url = f"{BASE}/snap_counts/snap_counts_{y}.parquet"
        try:
            frames.append(_download_parquet(url))
        except requests.HTTPError as e:
            print(f"    ! skip {y}: {e}")
    out = pd.concat(frames, ignore_index=True)
    _save(out, "snap_counts", "nflverse · snap_counts")


def fetch_injuries() -> None:
    print("→ injuries")
    frames = []
    for y in RECENT_YEARS:
        url = f"{BASE}/injuries/injuries_{y}.parquet"
        try:
            frames.append(_download_parquet(url))
        except requests.HTTPError as e:
            print(f"    ! skip {y}: {e}")
    out = pd.concat(frames, ignore_index=True)
    _save(out, "injuries", "nflverse · injuries")


def fetch_ngs() -> None:
    print("→ NextGen Stats")
    for stat in ("passing", "rushing", "receiving"):
        url = f"{BASE}/nextgen_stats/ngs_{stat}.parquet"
        df = _download_parquet(url)
        _save(df, f"ngs_{stat}", "nflverse · NextGen Stats")


def fetch_combine() -> None:
    print("→ combine")
    url = f"{BASE}/combine/combine.parquet"
    df = _download_parquet(url)
    _save(df, "combine", "nflverse · combine")


def fetch_draft() -> None:
    print("→ draft_picks")
    url = f"{BASE}/draft_picks/draft_picks.parquet"
    df = _download_parquet(url)
    _save(df, "draft_picks", "nflverse · draft_picks")


def fetch_players() -> None:
    """Player master table — useful for ESPN ID + cross-source linkage."""
    print("→ players (master IDs)")
    url = f"{BASE}/players/players.parquet"
    df = _download_parquet(url)
    _save(df, "players", "nflverse · players")


def main() -> int:
    started = time.time()
    print(f"Writing snapshot to {DATA_DIR}\n")

    steps = [
        fetch_rosters,
        fetch_contracts,
        fetch_stats_weekly,
        fetch_snap_counts,
        fetch_injuries,
        fetch_ngs,
        fetch_combine,
        fetch_draft,
        fetch_players,
    ]
    failures = []
    for step in steps:
        try:
            step()
        except Exception as e:  # noqa: BLE001
            failures.append((step.__name__, repr(e)))
            print(f"    ✗ {step.__name__} failed: {e}")

    print(f"\nDone in {time.time() - started:.1f}s")
    if failures:
        print("\nFailures:")
        for name, err in failures:
            print(f"  - {name}: {err}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
