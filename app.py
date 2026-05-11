"""2027 NFL Free Agent Intelligence Dashboard — Streamlit demo.

Run with:  streamlit run app.py
"""

from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st

ROOT = Path(__file__).parent
sys.path.insert(0, str(ROOT))

from lib import espn  # noqa: E402
from lib.fa_class import (  # noqa: E402
    derive_2027_fa_class,
    explode_yearly_cap,
    projected_2027_cap_space,
)
from lib.sources import SOURCES, caption, chip  # noqa: E402

DATA = ROOT / "data"
FA_CLASS_YEAR = 2027
TODAY = date.today()

st.set_page_config(
    page_title="2027 NFL FA Intel",
    page_icon="🏈",
    layout="wide",
)

# ──────────────────────────────────────────────────────────────────────────
# Data loading
# ──────────────────────────────────────────────────────────────────────────


@st.cache_data(show_spinner="Loading snapshot…")
def load_all() -> dict[str, pd.DataFrame]:
    return {
        "rosters": pd.read_parquet(DATA / "rosters.parquet"),
        "contracts": pd.read_parquet(DATA / "contracts.parquet"),
        "stats": pd.read_parquet(DATA / "stats_player_week.parquet"),
        "snaps": pd.read_parquet(DATA / "snap_counts.parquet"),
        "injuries": pd.read_parquet(DATA / "injuries.parquet"),
        "ngs_pass": pd.read_parquet(DATA / "ngs_passing.parquet"),
        "ngs_rush": pd.read_parquet(DATA / "ngs_rushing.parquet"),
        "ngs_rec": pd.read_parquet(DATA / "ngs_receiving.parquet"),
        "combine": pd.read_parquet(DATA / "combine.parquet"),
        "draft": pd.read_parquet(DATA / "draft_picks.parquet"),
        "players": pd.read_parquet(DATA / "players.parquet"),
    }


@st.cache_data(show_spinner="Deriving 2027 FA class…")
def build_views(_d: dict[str, pd.DataFrame]) -> dict[str, pd.DataFrame]:
    """Underscore param skips hashing — the dict contains contracts.cols arrays
    which pandas can't hash. Safe because _d only changes when load_all reruns
    (i.e., after a streamlit reload)."""
    fa = derive_2027_fa_class(_d["contracts"], _d["players"], _d["rosters"])
    yearly_cap = explode_yearly_cap(_d["contracts"])
    cap_2027 = projected_2027_cap_space(yearly_cap, _d["rosters"])
    return {"fa": fa, "yearly_cap": yearly_cap, "cap_2027": cap_2027}


data = load_all()
views = build_views(data)
fa: pd.DataFrame = views["fa"]


# ──────────────────────────────────────────────────────────────────────────
# Sidebar filters (global)
# ──────────────────────────────────────────────────────────────────────────

st.sidebar.title("Filters")
st.sidebar.caption(f"Snapshot: {TODAY:%b %d, %Y} · {len(fa)} players in 2027 FA class")

pos_options = sorted([p for p in fa["position"].dropna().unique()])
team_options = sorted([t for t in fa["team"].dropna().unique()])

f_pos = st.sidebar.multiselect("Position", pos_options, default=[])
f_team = st.sidebar.multiselect("Current team", team_options, default=[])
f_type = st.sidebar.multiselect("FA type", ["UFA", "RFA", "ERFA"], default=[])
f_age = st.sidebar.slider("Age (as of today)", 20, 40, (22, 36))
f_min_apy = st.sidebar.number_input("Min current APY ($M)", 0.0, 60.0, 0.0, 0.5)
f_search = st.sidebar.text_input("Search by name")

st.sidebar.markdown("---")
st.sidebar.markdown("**Snap-share filter** (last completed season)")
f_min_snap = st.sidebar.slider("Min 2025 snap %", 0, 100, 0)


def apply_filters(df: pd.DataFrame) -> pd.DataFrame:
    x = df.copy()
    if f_pos:
        x = x[x["position"].isin(f_pos)]
    if f_team:
        x = x[x["team"].isin(f_team)]
    if f_type:
        x = x[x["fa_type"].isin(f_type)]
    x = x[x["age"].between(f_age[0], f_age[1]) | x["age"].isna()]
    if f_min_apy > 0:
        x = x[x["apy"].fillna(0) >= f_min_apy]
    if f_search:
        x = x[x["player"].str.contains(f_search, case=False, na=False)]
    if f_min_snap > 0:
        snaps_25 = compute_snap_pct(data["snaps"], season=2025)
        x = x.merge(snaps_25, on="gsis_id", how="left")
        x = x[x["snap_pct_2025"].fillna(0) * 100 >= f_min_snap]
    return x


@st.cache_data
def compute_snap_pct(snaps: pd.DataFrame, season: int) -> pd.DataFrame:
    """Mean offense/defense snap % for the season, indexed by pfr_player_id.

    snaps_player table doesn't have gsis_id — join via pfr_player_id → players.
    """
    s = snaps[snaps["season"] == season].copy()
    s["snap_pct"] = s[["offense_pct", "defense_pct"]].max(axis=1)
    agg = (
        s.groupby("pfr_player_id", as_index=False)
        .agg(snap_pct_season=("snap_pct", "mean"), games_with_snap=("snap_pct", "size"))
    )
    players_link = data["players"][["pfr_id", "gsis_id"]].rename(columns={"pfr_id": "pfr_player_id"})
    out = agg.merge(players_link, on="pfr_player_id", how="left")
    out = out.dropna(subset=["gsis_id"]).rename(columns={"snap_pct_season": f"snap_pct_{season}"})
    return out[["gsis_id", f"snap_pct_{season}"]]


filt = apply_filters(fa)


# ──────────────────────────────────────────────────────────────────────────
# Header + source legend
# ──────────────────────────────────────────────────────────────────────────

col_h1, col_h2 = st.columns([0.7, 0.3])
with col_h1:
    st.title("🏈 2027 NFL Free Agent Intelligence")
    st.markdown(
        f"**Class entering FA in March 2027** · last completed season **2025** · "
        f"snapshot **{TODAY:%b %d, %Y}** · **{len(filt)} of {len(fa)}** players match filters"
    )
with col_h2:
    st.metric("Total 2027 FAs", f"{len(fa):,}")
    st.metric("UFAs in filter", f"{(filt['fa_type'] == 'UFA').sum():,}")

with st.expander("📚 Source legend & 'why this matters' (click to expand)"):
    for _, s in SOURCES.items():
        st.markdown(f"- {s['badge']} **{s['label']}** — {s['why']}  ·  [link]({s['url']})")


# ──────────────────────────────────────────────────────────────────────────
# Tabs
# ──────────────────────────────────────────────────────────────────────────

tab_overview, tab_player, tab_market, tab_health, tab_cap, tab_method = st.tabs(
    ["Overview", "Player Drilldown", "Market & Comps", "Health & Availability",
     "Team Cap Context", "Methodology"]
)


# ─── Tab 1 · Overview ────────────────────────────────────────────────────
with tab_overview:
    st.subheader("Who's in the 2027 class")
    st.caption(caption("contracts"))

    k1, k2, k3, k4 = st.columns(4)
    k1.metric("FAs in filter", f"{len(filt):,}")
    k2.metric("UFA", f"{(filt['fa_type']=='UFA').sum():,}")
    k3.metric("Median age", f"{filt['age'].median():.1f}" if not filt['age'].isna().all() else "—")
    k4.metric("Total $ left on books (sum APY)", f"${filt['apy'].sum():.0f}M")

    c1, c2 = st.columns([0.6, 0.4])
    with c1:
        st.markdown(f"#### By position · {chip('contracts')}")
        by_pos = filt["position"].value_counts().reset_index()
        by_pos.columns = ["position", "count"]
        fig = px.bar(by_pos, x="position", y="count")
        fig.update_layout(height=320, margin=dict(t=10, b=10, l=10, r=10))
        st.plotly_chart(fig, width="stretch")
    with c2:
        st.markdown(f"#### By FA type · {chip('rosters')}")
        by_type = filt["fa_type"].value_counts().reset_index()
        by_type.columns = ["fa_type", "count"]
        fig = px.pie(by_type, values="count", names="fa_type", hole=0.4)
        fig.update_layout(height=320, margin=dict(t=10, b=10, l=10, r=10))
        st.plotly_chart(fig, width="stretch")

    st.markdown(f"#### Top 30 by current APY · {chip('contracts')}")
    top30 = filt.head(30)[["player", "position", "team", "age", "fa_type", "apy", "value", "year_signed"]]
    st.dataframe(
        top30,
        width="stretch",
        column_config={
            "apy": st.column_config.NumberColumn("APY ($M)", format="$%.1f"),
            "value": st.column_config.NumberColumn("Total ($M)", format="$%.1f"),
        },
        hide_index=True,
    )

    st.markdown("#### Full filtered list")
    show_cols = [
        "player", "position", "team", "age", "fa_type", "years_of_experience",
        "apy", "value", "guaranteed", "year_signed", "years",
        "draft_year", "draft_round", "college_name",
    ]
    show_cols = [c for c in show_cols if c in filt.columns]
    st.dataframe(
        filt[show_cols],
        width="stretch",
        hide_index=True,
        column_config={
            "apy": st.column_config.NumberColumn("APY ($M)", format="$%.1f"),
            "value": st.column_config.NumberColumn("Total ($M)", format="$%.1f"),
            "guaranteed": st.column_config.NumberColumn("Gtd ($M)", format="$%.1f"),
        },
    )
    st.caption(caption("contracts"))


# ─── Tab 2 · Player Drilldown ────────────────────────────────────────────
with tab_player:
    st.subheader("Player Drilldown")
    st.markdown("*Pick a player from the filtered class to see every data point we can attach to them.*")

    if filt.empty:
        st.info("No players match the current filters.")
    else:
        # Player picker
        options = filt[["player", "team", "position", "gsis_id"]].copy()
        options["label"] = options.apply(lambda r: f"{r['player']} — {r['position']} · {r['team']}", axis=1)
        choice = st.selectbox("Choose a player", options["label"].tolist())
        sel = options[options["label"] == choice].iloc[0]
        prow = fa[fa["gsis_id"] == sel["gsis_id"]].iloc[0]

        # Header card
        hc1, hc2 = st.columns([0.18, 0.82])
        with hc1:
            espn_id = prow.get("espn_id")
            head = espn.headshot_url(espn_id) or prow.get("headshot_url")
            if head:
                st.image(head, width=130)
        with hc2:
            st.markdown(f"### {prow['player']}")
            st.markdown(
                f"**{prow['position']}** · {prow['team']} · age **{prow['age']:.1f}** "
                if pd.notna(prow.get("age")) else f"**{prow['position']}** · {prow['team']} "
            )
            badge_meta = []
            badge_meta.append(f"FA type: **{prow['fa_type']}**")
            if pd.notna(prow.get("years_of_experience")):
                badge_meta.append(f"Accrued seasons (proxy): **{int(prow['years_of_experience'])}**")
            if pd.notna(prow.get("draft_year")) and pd.notna(prow.get("draft_round")):
                badge_meta.append(f"Draft: **R{int(prow['draft_round'])}** ({int(prow['draft_year'])})")
            if pd.notna(prow.get("college_name")):
                badge_meta.append(f"College: **{prow['college_name']}**")
            st.markdown(" · ".join(badge_meta))

        # Current contract
        st.markdown(f"#### 💼 Current contract · {chip('contracts')}")
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("APY", f"${prow['apy']:.1f}M" if pd.notna(prow.get("apy")) else "—")
        c2.metric("Total value", f"${prow['value']:.1f}M" if pd.notna(prow.get("value")) else "—")
        c3.metric("Guaranteed", f"${prow['guaranteed']:.1f}M" if pd.notna(prow.get("guaranteed")) else "—")
        c4.metric("Signed", f"{int(prow['year_signed'])} · {int(prow['years'])}yr"
                  if pd.notna(prow.get("year_signed")) else "—")
        if pd.notna(prow.get("player_page")):
            st.markdown(f"[Full contract page at OverTheCap →]({prow['player_page']})")
        st.caption(SOURCES['contracts']['why'])

        # Production — pull from stats by gsis_id
        st.markdown(f"#### 📊 Production · last two seasons · {chip('weekly')}")
        ps = data["stats"][data["stats"]["player_id"] == sel["gsis_id"]]
        if ps.empty:
            st.info("No production stats in 2023–2025 for this player (possible OL / ST role — stats_player only covers skill + defensive box stats).")
        else:
            stat_cols_by_pos = {
                "QB": ["completions", "attempts", "passing_yards", "passing_tds", "passing_interceptions", "passing_epa", "passing_cpoe"],
                "RB": ["carries", "rushing_yards", "rushing_tds", "receptions", "receiving_yards", "rushing_epa"],
                "WR": ["targets", "receptions", "receiving_yards", "receiving_tds", "receiving_epa", "target_share", "wopr"],
                "TE": ["targets", "receptions", "receiving_yards", "receiving_tds", "receiving_epa"],
            }
            base_pos = prow["position"]
            cols_to_show = stat_cols_by_pos.get(base_pos, [
                "def_tackles_solo", "def_tackles_with_assist", "def_sacks", "def_interceptions",
                "def_pass_defended", "def_qb_hits", "def_tackles_for_loss"
            ])
            cols_to_show = [c for c in cols_to_show if c in ps.columns]
            season_agg = (
                ps.groupby("season")[cols_to_show].sum(numeric_only=True)
                .reset_index()
            )
            st.dataframe(season_agg, width="stretch", hide_index=True)
            st.caption("Counting stats summed by season. CPOE/EPA shown as season totals; reinterpret as per-attempt rates if needed.")

        # Snap counts trend
        st.markdown(f"#### 🟣 Snap share · {chip('snaps')}")
        # snap_counts has `player` (name) + pfr_player_id; we need pfr_id from players to join
        pfr_id = data["players"][data["players"]["gsis_id"] == sel["gsis_id"]]["pfr_id"]
        pfr_id = pfr_id.iloc[0] if not pfr_id.empty else None
        if pfr_id:
            sc = data["snaps"][data["snaps"]["pfr_player_id"] == pfr_id].copy()
            if not sc.empty:
                sc["snap_pct"] = sc[["offense_pct", "defense_pct"]].max(axis=1)
                fig = px.line(
                    sc.sort_values(["season", "week"]),
                    x="week", y="snap_pct", color="season",
                    markers=True,
                )
                fig.update_layout(height=300, margin=dict(t=10, b=10, l=10, r=10),
                                  yaxis_tickformat=".0%", yaxis_title="Snap %", xaxis_title="Week")
                st.plotly_chart(fig, width="stretch")
            else:
                st.info("No snap-count rows for this player in the cached seasons.")
        else:
            st.info("No PFR id available — can't join to snap counts.")

        # Injuries
        st.markdown(f"#### 🩹 Injury report history · {chip('injuries')}")
        inj = data["injuries"][data["injuries"]["gsis_id"] == sel["gsis_id"]].copy()
        if inj.empty:
            st.info("No injury-report entries 2023–2025. (Good or quiet — interpret carefully.)")
        else:
            inj_view = (
                inj[["season", "week", "report_primary_injury", "report_secondary_injury",
                     "report_status", "practice_primary_injury", "practice_status"]]
                .sort_values(["season", "week"], ascending=[False, True])
            )
            st.dataframe(inj_view, width="stretch", hide_index=True)
            yrs = inj.groupby("season").size().to_dict()
            st.caption("Report appearances per season: " + ", ".join(f"{y}: {n}" for y, n in sorted(yrs.items())))

        # NGS
        if prow["position"] in {"QB", "RB", "WR", "TE", "FB"}:
            st.markdown(f"#### 🎯 NextGen Stats · {chip('ngs')}")
            ngs_table = None
            if prow["position"] == "QB":
                ngs_table = data["ngs_pass"][data["ngs_pass"]["player_gsis_id"] == sel["gsis_id"]]
                show_ngs_cols = ["season", "week", "attempts", "completion_percentage",
                                 "completion_percentage_above_expectation", "avg_time_to_throw",
                                 "aggressiveness", "passer_rating"]
            elif prow["position"] == "RB":
                ngs_table = data["ngs_rush"][data["ngs_rush"]["player_gsis_id"] == sel["gsis_id"]]
                show_ngs_cols = ["season", "week", "rush_attempts", "rush_yards", "avg_rush_yards",
                                 "efficiency", "rush_yards_over_expected_per_att",
                                 "percent_attempts_gte_eight_defenders"]
            else:
                ngs_table = data["ngs_rec"][data["ngs_rec"]["player_gsis_id"] == sel["gsis_id"]]
                show_ngs_cols = ["season", "week", "targets", "receptions", "catch_percentage",
                                 "avg_separation", "avg_cushion", "yards", "avg_yac_above_expectation"]
            if ngs_table is not None and not ngs_table.empty:
                show_ngs_cols = [c for c in show_ngs_cols if c in ngs_table.columns]
                # Season summaries (week == 0 in nflverse NGS = season-level row)
                season_rows = ngs_table[ngs_table["week"] == 0][show_ngs_cols].sort_values("season", ascending=False)
                st.dataframe(season_rows, width="stretch", hide_index=True)
            else:
                st.info("No NGS rows for this player.")

        # Combine + draft pedigree
        st.markdown(f"#### 🏈 Combine & Draft · {chip('combine')}")
        comb = data["combine"][data["combine"]["pfr_id"] == pfr_id]
        draft_row = data["draft"][data["draft"]["gsis_id"] == sel["gsis_id"]]
        if not comb.empty:
            comb_cols = ["draft_year", "draft_round", "draft_ovr", "school", "ht", "wt",
                         "forty", "bench", "vertical", "broad_jump", "cone", "shuttle"]
            comb_cols = [c for c in comb_cols if c in comb.columns]
            st.dataframe(comb.iloc[[0]][comb_cols], width="stretch", hide_index=True)
        else:
            st.caption("No combine data (UDFA or pre-combine era).")
        if not draft_row.empty:
            d = draft_row.iloc[0]
            st.markdown(
                f"**Career awards:** Pro Bowls **{int(d.get('probowls') or 0)}** · "
                f"All-Pro **{int(d.get('allpro') or 0)}** · "
                f"weighted AV **{int(d.get('w_av') or 0)}** "
                f"({chip('combine')})"
            )

        # ESPN news + headshot (live fetch, cached)
        st.markdown(f"#### 📰 Latest news · {chip('espn')}")
        try:
            espn_id_int = int(espn_id) if pd.notna(espn_id) else None
        except (TypeError, ValueError):
            espn_id_int = None
        if espn_id_int:
            news = espn.get_player_news(espn_id_int, limit=5)
            if news:
                for n in news:
                    pub = n["published"][:10] if n["published"] else ""
                    if n["link"]:
                        st.markdown(f"- **[{n['headline']}]({n['link']})**  ·  *{pub}*")
                    else:
                        st.markdown(f"- **{n['headline']}**  ·  *{pub}*")
                    if n["description"]:
                        st.caption(n["description"])
            else:
                st.info("No recent ESPN headlines available.")
        else:
            st.info("No ESPN id on file — can't fetch news.")

        # PFF placeholder
        st.markdown(f"#### {chip('paid_pff')}")
        st.info("PFF grade slot (overall · pass-block · run-block · coverage · run-defense · pass-rush). "
                "Not connected — would slot in here with a key. Position-adjusted, the standard FO reference.")


# ─── Tab 3 · Market & Comps ──────────────────────────────────────────────
with tab_market:
    st.subheader("Market & Comps")
    st.markdown("*What recent comparable deals look like for the positions in your filter.*")

    target_positions = f_pos if f_pos else (["QB", "WR", "ED", "IDL", "CB"])
    st.caption(f"Showing comps for positions: **{', '.join(target_positions)}**")

    contracts = data["contracts"].copy()
    contracts["apy"] = pd.to_numeric(contracts["apy"], errors="coerce")
    contracts["year_signed"] = pd.to_numeric(contracts["year_signed"], errors="coerce")
    recent_comps = contracts[
        (contracts["year_signed"] >= 2023) &
        (contracts["position"].isin(target_positions)) &
        (contracts["is_active"] == True)  # noqa: E712
    ].copy()

    if recent_comps.empty:
        st.info("No comparable contracts in the last 3 years for these positions.")
    else:
        # Merge in age
        recent_comps = recent_comps.merge(
            fa[["gsis_id", "age"]], on="gsis_id", how="left"
        )

        st.markdown(f"#### APY vs age · contracts signed since 2023 · {chip('contracts')}")
        fig = px.scatter(
            recent_comps, x="age", y="apy", color="position",
            hover_data=["player", "team", "year_signed", "years", "guaranteed"],
            opacity=0.7,
        )
        fig.update_layout(
            height=400, margin=dict(t=10, b=10, l=10, r=10),
            yaxis_title="APY ($M)", xaxis_title="Age at signing-ish",
        )
        st.plotly_chart(fig, width="stretch")
        st.caption("Each dot is an active contract signed since 2023 at the chosen position. "
                   "Age column is current age, not age-at-signing.")

        st.markdown(f"#### APY distribution by position · {chip('contracts')}")
        fig2 = px.box(recent_comps, x="position", y="apy", points="outliers")
        fig2.update_layout(height=350, margin=dict(t=10, b=10, l=10, r=10), yaxis_title="APY ($M)")
        st.plotly_chart(fig2, width="stretch")

        st.markdown(f"#### Top 20 recent deals (since 2023) at these positions · {chip('contracts')}")
        top_recent = recent_comps.sort_values("apy", ascending=False).head(20)
        st.dataframe(
            top_recent[["player", "position", "team", "year_signed", "years",
                        "apy", "value", "guaranteed", "apy_cap_pct"]],
            width="stretch",
            hide_index=True,
            column_config={
                "apy": st.column_config.NumberColumn("APY ($M)", format="$%.1f"),
                "value": st.column_config.NumberColumn("Total ($M)", format="$%.1f"),
                "guaranteed": st.column_config.NumberColumn("Gtd ($M)", format="$%.1f"),
                "apy_cap_pct": st.column_config.NumberColumn("APY % of cap", format="%.3f"),
            },
        )


# ─── Tab 4 · Health & Availability ───────────────────────────────────────
with tab_health:
    st.subheader("Health & Availability")
    st.markdown("*Injury risk profile across the filtered class — guides guaranteed-money asks.*")
    st.caption(caption("injuries"))

    inj = data["injuries"].merge(
        filt[["gsis_id", "player"]], on="gsis_id", how="inner"
    )
    if inj.empty:
        st.info("No injury-report rows for the filtered class in 2023–2025.")
    else:
        per_player = (
            inj.groupby(["gsis_id", "player", "position", "team"], as_index=False)
            .agg(report_appearances=("week", "size"),
                 distinct_injuries=("report_primary_injury", "nunique"))
            .sort_values("report_appearances", ascending=False)
        )
        st.markdown(f"#### Players with the most injury-report appearances (2023–2025)")
        st.dataframe(per_player.head(40), width="stretch", hide_index=True)

        st.markdown(f"#### Most common injury types in this class · {chip('injuries')}")
        common = (
            inj["report_primary_injury"].dropna().value_counts()
            .head(15).reset_index()
        )
        common.columns = ["injury", "report_count"]
        fig = px.bar(common, x="injury", y="report_count")
        fig.update_layout(height=350, margin=dict(t=10, b=10, l=10, r=10))
        st.plotly_chart(fig, width="stretch")

    # Snap durability
    st.markdown(f"#### 🟣 Snap durability — 2025 mean snap % · {chip('snaps')}")
    sd = compute_snap_pct(data["snaps"], season=2025)
    sd_in = sd.merge(filt[["gsis_id", "player", "team", "position"]].drop_duplicates("gsis_id"),
                     on="gsis_id", how="inner")
    sd_in = sd_in.sort_values("snap_pct_2025", ascending=False)
    sd_in["snap_pct_2025"] = (sd_in["snap_pct_2025"] * 100).round(1)
    st.dataframe(sd_in.head(40), width="stretch", hide_index=True)
    st.caption("Mean of max(off%, def%) per game in 2025. High = workhorse; low = rotational.")


# ─── Tab 5 · Team Cap Context ────────────────────────────────────────────
with tab_cap:
    st.subheader("Team Cap Context — projected 2027 cap space")
    st.markdown(
        "*Each team's 2027 cap commitment vs an assumed **$290M** league cap. "
        "Negative = restructure / cut country. Numbers exclude dead money from future moves "
        "and assume current contracts hold.*"
    )
    st.caption(caption("cap"))

    cap = views["cap_2027"].copy()
    fig = px.bar(
        cap.sort_values("projected_cap_space_2027"),
        x="projected_cap_space_2027", y="team",
        orientation="h",
        hover_data=["committed_cap_2027", "players_under_contract_2027"],
        color="projected_cap_space_2027",
        color_continuous_scale="RdYlGn",
    )
    fig.update_layout(height=720, margin=dict(t=10, b=10, l=10, r=10),
                      xaxis_title="Projected cap space ($M)", yaxis_title="")
    st.plotly_chart(fig, width="stretch")

    st.markdown(f"#### Detail table · {chip('cap')}")
    st.dataframe(cap, width="stretch", hide_index=True,
                 column_config={
                     "committed_cap_2027": st.column_config.NumberColumn("Committed ($M)", format="$%.1f"),
                     "projected_cap_space_2027": st.column_config.NumberColumn("Space ($M)", format="$%.1f"),
                     "league_cap_2027_assumed": st.column_config.NumberColumn("League cap ($M)", format="$%.0f"),
                 })

    # Per-team own FAs
    st.markdown(f"#### Each team's own 2027 FAs · {chip('contracts')}")
    own_team = st.selectbox("Team", sorted(filt["team"].dropna().unique()) if not filt.empty else [])
    if own_team:
        own = fa[fa["team"] == own_team].sort_values("apy", ascending=False)
        st.dataframe(
            own[["player", "position", "age", "fa_type", "apy", "value", "year_signed", "years"]],
            width="stretch", hide_index=True,
            column_config={
                "apy": st.column_config.NumberColumn("APY ($M)", format="$%.1f"),
                "value": st.column_config.NumberColumn("Total ($M)", format="$%.1f"),
            },
        )


# ─── Tab 6 · Methodology ─────────────────────────────────────────────────
with tab_method:
    st.subheader("Methodology & Sources")

    st.markdown("#### What is a 2027 free agent?")
    st.markdown(
        """
A player whose current NFL contract's final season is **2026**. They hit the market in **March 2027**.

This dashboard derives them from the **OverTheCap contract dataset (via nflverse)**:
```
last_season = year_signed + years − 1
2027 FA class  =  contracts where  is_active == True  AND  last_season == 2026
```
Then we cross-reference the **players master** for current team / ESPN id / birth date,
and the **latest weekly roster** for confirmed current team.

**FA-type heuristic** (UFA / RFA / ERFA) is approximated from years of NFL experience:
≥4 → UFA, 3 → RFA, <3 → ERFA. Real CBA designations depend on accrued seasons and offers tendered;
treat this as a starting cut, not legal truth.
        """
    )

    st.markdown("#### Source-by-source — what we have")
    for _, s in SOURCES.items():
        st.markdown(f"- {s['badge']} **{s['label']}** — {s['why']}  ·  [link]({s['url']})")

    st.markdown("#### What's **missing** from this demo (the biggest gaps for an agency)")
    st.markdown("""
- **PFF grades** — position-adjusted player grades. Slot exists in player profile, no key plugged in.
- **Agent of record** — not in any free dataset. This is arguably the #1 gap for a player-agency dashboard.
- **Social / marketability metrics** — IG/X followers, engagement, endorsement deal value. No free source; would need a manual scraper or paid feed (e.g., MVPindex, Hookit).
- **Real-time news ticker** — ESPN endpoint is per-player only; a class-wide news firehose would need a feed (NFL News API, or paid aggregator).
- **Contract incentives detail** — the OTC dataset has cap numbers and base salary by year, but not the LTBE/NLTBE incentive structure. Critical for late-career deal modeling.
- **Live cap projections** — current implementation uses sum of cap_number for 2027; doesn't model void years, dead money from future cuts, or the actual 2027 cap (assumes $290M).
- **Comp pick implications** — OTC has a "2027 Compensatory Picks Potential" page. Worth wiring in for teams who are sensitive to letting walk-FAs leave.
    """)

    st.markdown("#### Refreshing the snapshot")
    st.code("python fetch_data.py", language="bash")
    st.caption("Re-runs every source. ~13s. Streamlit will auto-pick up the new parquets on next reload.")

    st.markdown("#### Caveats on cap-space numbers")
    st.markdown("""
- Computed from each active contract's `cap_number` field at year `2027`, attributed to the player's
  *current* team (not the team listed in the contract — that string can read "CAR/PHI" for traded players).
- Assumes the 2027 league cap is **$290M**. Adjust in `lib/fa_class.py` if you want a different scenario.
- Doesn't model void-year proration kicking in, dead money from cuts, RFA/ERFA tender obligations, or the
  rookie pool. Treat as a **directional ranking**, not a settled number.
    """)
