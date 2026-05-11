"""Derive the 2027 NFL Free Agent class and supporting team-cap views."""

from __future__ import annotations

from datetime import date

import numpy as np
import pandas as pd

FA_CLASS_YEAR = 2027
FINAL_CONTRACT_SEASON = FA_CLASS_YEAR - 1  # 2026
TODAY = pd.Timestamp(date.today())

# OverTheCap team-name (e.g. "Bengals") to standard NFL abbreviation, so we
# can join contracts to rosters/players.
OTC_TO_ABBR = {
    "Cardinals": "ARI", "Falcons": "ATL", "Ravens": "BAL", "Bills": "BUF",
    "Panthers": "CAR", "Bears": "CHI", "Bengals": "CIN", "Browns": "CLE",
    "Cowboys": "DAL", "Broncos": "DEN", "Lions": "DET", "Packers": "GB",
    "Texans": "HOU", "Colts": "IND", "Jaguars": "JAX", "Chiefs": "KC",
    "Raiders": "LV", "Chargers": "LAC", "Rams": "LA", "Dolphins": "MIA",
    "Vikings": "MIN", "Patriots": "NE", "Saints": "NO", "Giants": "NYG",
    "Jets": "NYJ", "Eagles": "PHI", "Steelers": "PIT", "49ers": "SF",
    "Seahawks": "SEA", "Buccaneers": "TB", "Titans": "TEN", "Commanders": "WAS",
}


def _fa_type(years_exp) -> str:
    """Heuristic FA type from accrued years_exp.

    Real CBA logic depends on accrued seasons, not just years_exp, but this is
    the closest proxy in nflverse rosters/players data.
    """
    if pd.isna(years_exp):
        return "Unknown"
    y = int(years_exp)
    if y >= 4:
        return "UFA"
    if y == 3:
        return "RFA"
    return "ERFA"


def _age_from_dob(dob) -> float:
    if pd.isna(dob):
        return np.nan
    try:
        d = pd.Timestamp(dob)
    except (TypeError, ValueError):
        return np.nan
    yrs = (TODAY - d).days / 365.25
    return round(yrs, 1)


def derive_2027_fa_class(
    contracts: pd.DataFrame,
    players: pd.DataFrame,
    rosters: pd.DataFrame,
) -> pd.DataFrame:
    """One row per 2027 free agent with identity + contract terms.

    Join key chain:
      contracts.gsis_id  →  players.gsis_id  (master IDs, ESPN id, latest team)
                         →  rosters[2026].gsis_id  (most recent team confirmation)
    """
    c = contracts.copy()
    for col in ("year_signed", "years", "value", "apy", "guaranteed"):
        c[col] = pd.to_numeric(c[col], errors="coerce")

    c = c.dropna(subset=["year_signed", "years"])
    c["last_season"] = (c["year_signed"] + c["years"] - 1).astype(int)

    fa = c[(c["last_season"] == FINAL_CONTRACT_SEASON) & (c["is_active"] == True)].copy()  # noqa: E712

    # Deduplicate any double-active rows: keep highest APY then most recent
    fa = (
        fa.sort_values(["apy", "year_signed"], ascending=False)
        .drop_duplicates(subset=["gsis_id"], keep="first")
    )

    # Player master gives us espn_id, latest_team, birth_date, ngs_position, etc.
    p = players[[
        "gsis_id", "display_name", "first_name", "last_name", "position", "position_group",
        "birth_date", "espn_id", "otc_id", "pfr_id", "headshot",
        "college_name", "latest_team", "years_of_experience", "draft_year",
        "draft_round", "draft_pick", "rookie_season", "last_season",
    ]].copy()

    # Players master has no `team` column → no collision. But `position` is in both;
    # keep contracts.position as canonical, drop players.position
    p_collision = [c for c in p.columns if c in fa.columns and c not in ("gsis_id",)]
    p = p.drop(columns=p_collision)
    fa = fa.merge(p, on="gsis_id", how="left")
    fa = fa.rename(columns={"team": "team_otc"})  # OTC-style team name ("Bengals")

    # Latest roster team (most recent season available) → standard abbr ("CIN")
    latest = rosters.sort_values("season").drop_duplicates("gsis_id", keep="last")
    fa = fa.merge(
        latest[["gsis_id", "team", "depth_chart_position", "jersey_number"]],
        on="gsis_id", how="left",
    )
    fa["team"] = fa["team"].where(fa["team"].notna(), fa["team_otc"].map(OTC_TO_ABBR))

    # Age: prefer players.birth_date, fall back to contracts.date_of_birth
    if "date_of_birth" in fa.columns:
        fa["birth_date"] = fa["birth_date"].fillna(fa["date_of_birth"])
    fa["age"] = fa["birth_date"].apply(_age_from_dob)

    fa["fa_type"] = fa["years_of_experience"].apply(_fa_type)
    fa["fa_class"] = FA_CLASS_YEAR

    # Headshot: prefer ESPN (live URL) for player profile; fall back to nflverse static
    fa["headshot_url"] = fa["headshot"]

    # Drop players whose career clearly ended (last_season < 2024 = retired/cut)
    fa = fa[(fa["last_season"].fillna(9999) >= 2024) | fa["last_season"].isna()]

    # Display-friendly column ordering
    keep = [
        "player", "gsis_id", "espn_id", "otc_id", "pfr_id",
        "position", "position_group", "depth_chart_position",
        "team", "team_otc" if "team_otc" in fa.columns else None,
        "age", "fa_type", "years_of_experience",
        "apy", "value", "guaranteed", "year_signed", "years", "apy_cap_pct",
        "inflated_apy", "inflated_value", "inflated_guaranteed",
        "draft_year", "draft_round", "draft_pick",
        "college_name", "headshot_url", "player_page",
    ]
    keep = [c for c in keep if c and c in fa.columns]
    fa = fa[keep].sort_values("apy", ascending=False, na_position="last")

    return fa.reset_index(drop=True)


def explode_yearly_cap(contracts: pd.DataFrame) -> pd.DataFrame:
    """Explode the `cols` array (per-year cap breakdown) into long form.

    Each contract has a `cols` field: array of dicts keyed by year with
    cap_number, base_salary, prorated_bonus, cash_paid, etc. We unnest into one
    row per (gsis_id, year).
    """
    rows = []
    sub = contracts[contracts["is_active"] == True][["gsis_id", "player", "position", "team", "cols"]].copy()  # noqa: E712
    for _, r in sub.iterrows():
        cols = r["cols"]
        if cols is None or not hasattr(cols, "__iter__"):
            continue
        for entry in cols:
            if not isinstance(entry, dict):
                continue
            yr = entry.get("year")
            if yr in (None, "Total"):
                continue
            try:
                yr_int = int(yr)
            except (TypeError, ValueError):
                continue
            rows.append({
                "gsis_id": r["gsis_id"],
                "player": r["player"],
                "position": r["position"],
                "team": r["team"],  # OTC team name
                "year": yr_int,
                "cap_number": entry.get("cap_number"),
                "cap_percent": entry.get("cap_percent"),
                "base_salary": entry.get("base_salary"),
                "prorated_bonus": entry.get("prorated_bonus"),
                "cash_paid": entry.get("cash_paid"),
            })
    return pd.DataFrame(rows)


def projected_2027_cap_space(
    yearly_cap: pd.DataFrame,
    rosters: pd.DataFrame,
    league_cap_2027: float = 290.0,  # millions
) -> pd.DataFrame:
    """Per-team 2027 cap commitment vs assumed league cap.

    We attribute each player's 2027 cap hit to their *current* team (latest
    roster snapshot), not the contract's team-history string — which can read
    "CAR/PHI" for traded players. Values are in millions of dollars.
    """
    latest_team = (
        rosters.sort_values("season")
        .drop_duplicates("gsis_id", keep="last")[["gsis_id", "team"]]
        .rename(columns={"team": "current_team"})
    )
    on_book = yearly_cap[yearly_cap["year"] == 2027].merge(
        latest_team, on="gsis_id", how="left"
    )
    on_book = on_book.dropna(subset=["current_team"])

    by_team = on_book.groupby("current_team", as_index=False).agg(
        committed_cap_2027=("cap_number", "sum"),
        players_under_contract_2027=("gsis_id", "nunique"),
    ).rename(columns={"current_team": "team"})
    by_team["projected_cap_space_2027"] = league_cap_2027 - by_team["committed_cap_2027"]
    by_team["league_cap_2027_assumed"] = league_cap_2027
    return by_team.sort_values("projected_cap_space_2027", ascending=False).reset_index(drop=True)
