import os
import streamlit as st
import pandas as pd
from collections import Counter

# Streamlit Cloud injects secrets — pick up DATABASE_URL from there
try:
    if "DATABASE_URL" in st.secrets:
        os.environ["DATABASE_URL"] = st.secrets["DATABASE_URL"]
except Exception:
    pass

from db import get_ads, get_stats, get_industry_breakdown, get_objective_breakdown, init_db

st.set_page_config(page_title="TikTok Ads Trendwatcher", layout="wide", page_icon="📊")

INDUSTRY_NAMES = {
    "label_10000000000": "Education",
    "label_10102000000": "Higher Education",
    "label_10103000000": "Overseas Education",
    "label_10104000000": "Vocational Training",
    "label_10105000000": "Language Training",
    "label_11101000000": "Automotive",
    "label_14000000000": "Beauty",
    "label_14103000000": "Skincare",
    "label_22108000000": "Software & Apps",
    "label_22110000000": "Gaming",
    "label_23105000000": "Music",
    "label_23109000000": "Movies",
    "label_23116000000": "Humor",
    "label_23125000000": "Lifestyle",
    "label_27101000000": "Food",
    "label_30102000000": "E-commerce",
}

OBJECTIVE_NAMES = {
    "campaign_objective_conversion": "Conversions",
    "campaign_objective_video_view": "Video Views",
    "campaign_objective_traffic": "Traffic",
    "campaign_objective_app_promotion": "App Installs",
    "campaign_objective_reach": "Reach",
    "campaign_objective_lead_generation": "Lead Gen",
    "campaign_objective_community_interaction": "Community",
}


def friendly_industry(key: str) -> str:
    return INDUSTRY_NAMES.get(key, key.replace("label_", "id:") if key else "Unknown")


def friendly_objective(key: str) -> str:
    return OBJECTIVE_NAMES.get(key, key.replace("campaign_objective_", "").replace("_", " ").title() if key else "Unknown")


init_db()
stats = get_stats()

# ── Sidebar ──────────────────────────────────────────────────────────────────
st.sidebar.title("📊 TikTok Trendwatcher")
st.sidebar.markdown("---")

view = st.sidebar.radio(
    "View",
    ["🌍 All TikTok (Worldwide)", "🇩🇪 Germany", "🎓 EdTech Only"],
)

sort_by = st.sidebar.selectbox("Sort by", ["Likes", "CTR", "Spend", "Duration"])
limit = st.sidebar.slider("Show top N ads", 10, 200, 50)

st.sidebar.markdown("---")
st.sidebar.markdown("**Data Status**")
if stats:
    for row in stats:
        st.sidebar.markdown(
            f"- **{row['source']}**: {row['count']} ads "
            f"({row['edtech_count']} EdTech) · _{row['last_update'][:10]}_"
        )
else:
    st.sidebar.warning("No data yet. Run `python3 sync.py` first.")

# ── Load data ─────────────────────────────────────────────────────────────────
source_map = {
    "🌍 All TikTok (Worldwide)": "worldwide",
    "🇩🇪 Germany": "germany",
    "🎓 EdTech Only": None,
}
source = source_map[view]
edtech_only = view == "🎓 EdTech Only"

ads = get_ads(source=source, edtech_only=edtech_only, limit=limit)

if not ads:
    st.warning("No data yet — run `python3 sync.py` in the terminal first.")
    st.code("cd /Users/nikitamikhailov/Documents/SternMeister/trendwatcher && python3 sync.py")
    st.stop()

df = pd.DataFrame(ads)
sort_col = {"Likes": "like_count", "CTR": "ctr", "Spend": "cost", "Duration": "duration"}[sort_by]
df = df.sort_values(sort_col, ascending=False).reset_index(drop=True)

# ── Header metrics ────────────────────────────────────────────────────────────
st.title(f"{view}")
col1, col2, col3, col4, col5, col6 = st.columns(6)
col1.metric("Total ads", len(df))
col2.metric("Avg likes", f"{df['like_count'].mean():,.0f}")
col3.metric("Avg CTR", f"{df['ctr'].mean():.2f}%")
col4.metric("Avg duration", f"{df['duration'].mean():.1f}s")
col5.metric("High spend (lvl 2+)", int((df["cost"] >= 2).sum()))
col6.metric("EdTech ads", int(df["is_edtech"].sum()))

st.markdown("---")

# ── Tabs ──────────────────────────────────────────────────────────────────────
tab1, tab2, tab3 = st.tabs(["📋 Top Ads", "📊 Trends", "🏭 Industries"])

with tab1:
    for i, ad in df.head(limit).iterrows():
        rank = i + 1
        brand = ad["brand_name"] or "Unknown brand"
        title = ad["ad_title"] or "No title"
        edtech_badge = " 🎓" if ad["is_edtech"] else ""

        spend_icon = "💰" * max(1, int(ad["cost"])) if ad["cost"] else ""
        with st.expander(f"#{rank} {brand}{edtech_badge} — {ad['like_count']:,} likes | CTR {ad['ctr']:.2f}% | {spend_icon} Spend lvl {int(ad['cost'])}"):

            c1, c2 = st.columns([1, 2])
            with c1:
                if ad["video_cover"]:
                    st.image(ad["video_cover"], width=220)
                else:
                    st.write("_(no preview)_")
            with c2:
                st.markdown(f"**Brand:** {brand}")
                st.markdown(f"**Title:** {title[:120]}")
                st.markdown(
                    f"❤️ {ad['like_count']:,} &nbsp; 💬 {ad['comment_count']:,} &nbsp; "
                    f"↗️ {ad['share_count']:,} &nbsp; CTR {ad['ctr']:.2f}% &nbsp; "
                    f"{'💰' * max(1, int(ad['cost']))} Spend lvl {int(ad['cost'])}"
                )
                st.markdown(
                    f"🏭 {friendly_industry(ad['industry_key'])} &nbsp;·&nbsp; "
                    f"🎯 {friendly_objective(ad['objective_key'])} &nbsp;·&nbsp; "
                    f"⏱ {ad['duration']:.1f}s"
                )
                if ad["video_url"]:
                    st.markdown(f"[▶ Watch video]({ad['video_url']})")
                st.caption(f"Fetched: {ad['fetched_at'][:10]}")

with tab2:
    col_l, col_r = st.columns(2)

    with col_l:
        st.subheader("Top objectives")
        obj_df = df.groupby("objective_key").size().reset_index(name="count")
        obj_df["objective"] = obj_df["objective_key"].map(friendly_objective)
        obj_df = obj_df.sort_values("count", ascending=False)
        st.bar_chart(obj_df.set_index("objective")["count"])

    with col_r:
        st.subheader("Video duration distribution")
        dur_bins = pd.cut(df["duration"], bins=[0, 5, 10, 15, 30, 60, 999],
                          labels=["0-5s", "5-10s", "10-15s", "15-30s", "30-60s", "60s+"])
        dur_df = dur_bins.value_counts().sort_index()
        st.bar_chart(dur_df)

    col_l2, col_r2 = st.columns(2)
    with col_l2:
        st.subheader("Spend level distribution")
        spend_df = df["cost"].value_counts().sort_index()
        spend_df.index = [f"Level {i} {'💰' * max(1, int(i))}" for i in spend_df.index]
        st.bar_chart(spend_df)

    with col_r2:
        st.subheader("Engagement by CTR range")
        ctr_bins = pd.cut(df["ctr"], bins=[-1, 0.5, 1, 2, 5, 100],
                          labels=["<0.5%", "0.5-1%", "1-2%", "2-5%", "5%+"])
        ctr_df = ctr_bins.value_counts().sort_index()
        st.bar_chart(ctr_df)

with tab3:
    st.subheader("Industry breakdown")
    ind_df = df.groupby("industry_key").agg(
        count=("id", "size"),
        avg_likes=("like_count", "mean"),
        avg_ctr=("ctr", "mean"),
        avg_spend=("cost", "mean"),
    ).reset_index()
    ind_df["industry"] = ind_df["industry_key"].map(friendly_industry)
    ind_df = ind_df.sort_values("count", ascending=False)

    st.dataframe(
        ind_df[["industry", "count", "avg_likes", "avg_ctr", "avg_spend"]].rename(columns={
            "industry": "Industry", "count": "# Ads",
            "avg_likes": "Avg Likes", "avg_ctr": "Avg CTR %", "avg_spend": "Avg Spend Lvl",
        }).style.format({"Avg Likes": "{:.0f}", "Avg CTR %": "{:.2f}", "Avg Spend Lvl": "{:.1f}"}),
        use_container_width=True,
        hide_index=True,
    )
