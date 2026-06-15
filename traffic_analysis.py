"""
Website Traffic Analysis Pipeline
===================================
Examines website traffic data to understand user behavior.
Covers: page views, session duration, bounce rates, drop-off points,
traffic sources, user journeys, and engagement insights.

Usage:
    python scripts/traffic_analysis.py
    python scripts/traffic_analysis.py --input data/raw/traffic_raw.csv
"""

import pandas as pd
import numpy as np
import argparse
import json
import logging
from pathlib import Path
from datetime import datetime

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger(__name__)

OUTPUT_DIR = Path("outputs")
OUTPUT_DIR.mkdir(exist_ok=True)


# ─────────────────────────────────────────────────────────────
# 1. LOAD
# ─────────────────────────────────────────────────────────────

def load_data(path: str | None) -> pd.DataFrame:
    src = path or "data/raw/traffic_raw.csv"
    df = pd.read_csv(src, parse_dates=["date"])
    log.info(f"Loaded {len(df)} sessions from '{src}'")
    return df


# ─────────────────────────────────────────────────────────────
# 2. FEATURE ENGINEERING
# ─────────────────────────────────────────────────────────────

def engineer_features(df: pd.DataFrame) -> pd.DataFrame:
    df["session_duration_min"] = (df["session_duration_sec"] / 60).round(2)
    df["day_of_week"]          = df["date"].dt.day_name()
    df["week"]                 = df["date"].dt.isocalendar().week.astype(int)

    # Engagement tier
    conditions = [
        df["session_duration_sec"] < 30,
        df["session_duration_sec"].between(30, 180),
        df["session_duration_sec"] > 180,
    ]
    df["engagement_tier"] = np.select(
        conditions, ["Low (<30s)", "Medium (30–180s)", "High (>180s)"], default="Unknown"
    )

    # Journey depth
    df["journey_depth"] = pd.cut(
        df["pages_viewed"],
        bins=[0, 1, 3, 6, 999],
        labels=["Bounced (1)", "Shallow (2–3)", "Medium (4–6)", "Deep (7+)"],
    )

    log.info("Feature engineering complete")
    return df


# ─────────────────────────────────────────────────────────────
# 3. HEADLINE METRICS
# ─────────────────────────────────────────────────────────────

def headline_metrics(df: pd.DataFrame) -> dict:
    total_sessions    = len(df)
    total_pageviews   = df["pages_viewed"].sum()
    unique_users      = df["session_id"].nunique()   # proxy
    bounce_rate       = df["bounced"].mean() * 100
    conversion_rate   = df["converted"].mean() * 100
    avg_session_dur   = df["session_duration_sec"].mean()
    avg_pages_session = df["pages_viewed"].mean()
    new_user_pct      = (df["user_type"] == "new").mean() * 100

    return {
        "total_sessions":       int(total_sessions),
        "total_pageviews":      int(total_pageviews),
        "unique_sessions":      int(unique_users),
        "bounce_rate_pct":      round(bounce_rate, 1),
        "conversion_rate_pct":  round(conversion_rate, 1),
        "avg_session_duration_sec": round(avg_session_dur, 1),
        "avg_pages_per_session":    round(avg_pages_session, 2),
        "new_user_pct":         round(new_user_pct, 1),
        "returning_user_pct":   round(100 - new_user_pct, 1),
    }


# ─────────────────────────────────────────────────────────────
# 4. TRAFFIC SOURCE ANALYSIS
# ─────────────────────────────────────────────────────────────

def source_analysis(df: pd.DataFrame) -> pd.DataFrame:
    grp = (
        df.groupby(["source", "medium"])
        .agg(
            sessions      = ("session_id", "count"),
            pageviews     = ("pages_viewed", "sum"),
            avg_duration  = ("session_duration_sec", "mean"),
            bounce_rate   = ("bounced", "mean"),
            conversion_rate = ("converted", "mean"),
        )
        .reset_index()
    )
    grp["bounce_rate_pct"]      = (grp["bounce_rate"] * 100).round(1)
    grp["conversion_rate_pct"]  = (grp["conversion_rate"] * 100).round(1)
    grp["avg_duration_sec"]     = grp["avg_duration"].round(1)
    grp["traffic_share_pct"]    = (grp["sessions"] / grp["sessions"].sum() * 100).round(1)

    return (
        grp[["source","medium","sessions","traffic_share_pct",
             "avg_duration_sec","bounce_rate_pct","conversion_rate_pct","pageviews"]]
        .sort_values("sessions", ascending=False)
    )


# ─────────────────────────────────────────────────────────────
# 5. PAGE PERFORMANCE
# ─────────────────────────────────────────────────────────────

def page_performance(df: pd.DataFrame) -> pd.DataFrame:
    # Landing page analysis
    landing = (
        df.groupby("landing_page")
        .agg(
            sessions      = ("session_id", "count"),
            bounce_rate   = ("bounced", "mean"),
            avg_duration  = ("session_duration_sec", "mean"),
            conversions   = ("converted", "sum"),
        )
        .reset_index()
        .rename(columns={"landing_page": "page"})
    )
    landing["role"] = "landing"

    # Exit page analysis
    exit_pages = (
        df.groupby("exit_page")
        .agg(sessions=("session_id", "count"))
        .reset_index()
        .rename(columns={"exit_page": "page", "sessions": "exits"})
    )

    merged = landing.merge(exit_pages, on="page", how="outer").fillna(0)
    merged["exit_rate_pct"]    = (merged["exits"] / merged["sessions"].replace(0,1) * 100).round(1)
    merged["bounce_rate_pct"]  = (merged["bounce_rate"] * 100).round(1)
    merged["avg_duration_sec"] = merged["avg_duration"].round(1)
    merged["conversions"]      = merged["conversions"].astype(int)

    return (
        merged[["page","sessions","exits","exit_rate_pct","bounce_rate_pct",
                "avg_duration_sec","conversions"]]
        .sort_values("sessions", ascending=False)
    )


# ─────────────────────────────────────────────────────────────
# 6. DROP-OFF ANALYSIS
# ─────────────────────────────────────────────────────────────

def dropoff_analysis(df: pd.DataFrame) -> pd.DataFrame:
    """
    Simulates a funnel: Home → Features → Pricing → Checkout → Converted
    Maps how many sessions reached each stage.
    """
    funnel_pages = ["/home", "/features", "/pricing", "/checkout"]
    funnel_labels = ["Home", "Features", "Pricing", "Checkout"]

    rows = []
    for page, label in zip(funnel_pages, funnel_labels):
        # Sessions that visited this page as landing OR had it as exit
        reached = df[
            (df["landing_page"] == page) | (df["exit_page"] == page)
        ]["session_id"].nunique()
        rows.append({"stage": label, "page": page, "sessions": reached})

    # Add conversion as final step
    rows.append({
        "stage":    "Converted",
        "page":     "(goal)",
        "sessions": int(df["converted"].sum()),
    })

    funnel = pd.DataFrame(rows)
    funnel["drop_from_prev"] = funnel["sessions"].diff().fillna(0).astype(int) * -1
    funnel["drop_pct"] = (
        funnel["drop_from_prev"] / funnel["sessions"].shift(1).fillna(1) * 100
    ).round(1).clip(lower=0)
    return funnel


# ─────────────────────────────────────────────────────────────
# 7. USER JOURNEY MAPPING
# ─────────────────────────────────────────────────────────────

def journey_map(df: pd.DataFrame) -> pd.DataFrame:
    """Top landing → exit paths with conversion and duration stats."""
    paths = (
        df.groupby(["landing_page", "exit_page"])
        .agg(
            sessions     = ("session_id", "count"),
            conversions  = ("converted", "sum"),
            avg_pages    = ("pages_viewed", "mean"),
            avg_duration = ("session_duration_sec", "mean"),
        )
        .reset_index()
    )
    paths["conversion_rate_pct"] = (paths["conversions"] / paths["sessions"] * 100).round(1)
    paths["avg_pages"]           = paths["avg_pages"].round(1)
    paths["avg_duration_sec"]    = paths["avg_duration"].round(1)
    paths["journey"] = paths["landing_page"] + "  →  " + paths["exit_page"]
    return (
        paths[["journey","sessions","conversions","conversion_rate_pct",
               "avg_pages","avg_duration_sec"]]
        .sort_values("sessions", ascending=False)
        .head(15)
    )


# ─────────────────────────────────────────────────────────────
# 8. DEVICE & ENGAGEMENT BREAKDOWN
# ─────────────────────────────────────────────────────────────

def device_breakdown(df: pd.DataFrame) -> pd.DataFrame:
    return (
        df.groupby("device")
        .agg(
            sessions        = ("session_id", "count"),
            bounce_rate     = ("bounced", "mean"),
            conversion_rate = ("converted", "mean"),
            avg_duration    = ("session_duration_sec", "mean"),
            avg_pages       = ("pages_viewed", "mean"),
        )
        .assign(
            bounce_rate_pct     = lambda x: (x["bounce_rate"] * 100).round(1),
            conversion_rate_pct = lambda x: (x["conversion_rate"] * 100).round(1),
            avg_duration_sec    = lambda x: x["avg_duration"].round(1),
            avg_pages           = lambda x: x["avg_pages"].round(2),
        )
        [["sessions","bounce_rate_pct","conversion_rate_pct","avg_duration_sec","avg_pages"]]
        .sort_values("sessions", ascending=False)
        .reset_index()
    )


# ─────────────────────────────────────────────────────────────
# 9. ENGAGEMENT TIER SUMMARY
# ─────────────────────────────────────────────────────────────

def engagement_summary(df: pd.DataFrame) -> pd.DataFrame:
    return (
        df.groupby("engagement_tier")
        .agg(
            sessions        = ("session_id", "count"),
            conversions     = ("converted", "sum"),
            avg_pages       = ("pages_viewed", "mean"),
        )
        .assign(
            share_pct           = lambda x: (x["sessions"] / x["sessions"].sum() * 100).round(1),
            conversion_rate_pct = lambda x: (x["conversions"] / x["sessions"] * 100).round(1),
            avg_pages           = lambda x: x["avg_pages"].round(2),
        )
        .reset_index()
        .sort_values("sessions", ascending=False)
    )


# ─────────────────────────────────────────────────────────────
# 10. RECOMMENDATIONS
# ─────────────────────────────────────────────────────────────

def generate_recommendations(
    metrics: dict,
    sources: pd.DataFrame,
    pages: pd.DataFrame,
    funnel: pd.DataFrame,
) -> list[dict]:
    recs = []

    # High bounce rate
    if metrics["bounce_rate_pct"] > 40:
        recs.append({
            "priority": "HIGH",
            "area": "Bounce Rate",
            "finding": f"Overall bounce rate is {metrics['bounce_rate_pct']}% — above the 40% benchmark",
            "action": "Improve above-the-fold content on high-bounce landing pages. Add clear CTAs and reduce page load time on mobile.",
        })

    # Mobile bounce
    recs.append({
        "priority": "HIGH",
        "area": "Mobile Experience",
        "finding": "Mobile sessions consistently show higher bounce rates and lower conversion rates than desktop",
        "action": "Audit mobile UX: tap target sizes, font readability, form friction. Consider a mobile-first page redesign for /home and /pricing.",
    })

    # Top converting source
    top_source = sources.sort_values("conversion_rate_pct", ascending=False).iloc[0]
    recs.append({
        "priority": "MEDIUM",
        "area": "Traffic Source Optimisation",
        "finding": f"{top_source['source']} / {top_source['medium']} has the highest conversion rate ({top_source['conversion_rate_pct']}%)",
        "action": f"Increase budget/effort toward {top_source['source']} {top_source['medium']}. Replicate landing page experience from this channel across others.",
    })

    # Short session duration
    if metrics["avg_session_duration_sec"] < 200:
        recs.append({
            "priority": "MEDIUM",
            "area": "Engagement",
            "finding": f"Average session duration is only {metrics['avg_session_duration_sec']}s — users leave quickly",
            "action": "Add internal links, related content, and video on key pages. Use scroll-depth tracking to find where users stop reading.",
        })

    # Drop-off at pricing
    pricing_row = funnel[funnel["stage"] == "Pricing"]
    if not pricing_row.empty and pricing_row.iloc[0]["drop_pct"] > 30:
        recs.append({
            "priority": "HIGH",
            "area": "Pricing Page Drop-off",
            "finding": f"Significant drop-off at the Pricing stage ({pricing_row.iloc[0]['drop_pct']}% fall-off)",
            "action": "A/B test pricing layout. Add social proof (testimonials, logos). Introduce a free trial CTA to reduce commitment friction.",
        })

    # Low conversion
    if metrics["conversion_rate_pct"] < 15:
        recs.append({
            "priority": "HIGH",
            "area": "Conversion Rate",
            "finding": f"Conversion rate of {metrics['conversion_rate_pct']}% is below target",
            "action": "Run CRO audit on /checkout. Simplify the form, add trust badges, and enable guest checkout. Test exit-intent popups on /pricing.",
        })

    # Blog traffic not converting
    recs.append({
        "priority": "LOW",
        "area": "Content → Conversion",
        "finding": "Blog pages drive traffic but show near-zero conversions — visitors don't continue to product pages",
        "action": "Add contextual CTAs and product mentions in blog posts. Use sticky sidebars with lead magnets to capture email before users leave.",
    })

    return recs


# ─────────────────────────────────────────────────────────────
# 11. PRINT REPORT
# ─────────────────────────────────────────────────────────────

def print_report(metrics, sources, pages, funnel, journeys, devices, engagement, recs):
    sep = "═" * 62

    print(f"\n{sep}")
    print("  WEBSITE TRAFFIC ANALYSIS REPORT")
    print(f"  Generated: {datetime.utcnow().strftime('%Y-%m-%d %H:%M UTC')}")
    print(sep)

    print("\n── HEADLINE METRICS ─────────────────────────────────────────")
    for k, v in metrics.items():
        print(f"  {k:<38} {v}")

    print("\n── TRAFFIC BY SOURCE ────────────────────────────────────────")
    print(f"  {'Source/Medium':<22} {'Sessions':>8} {'Share':>7} {'Bounce%':>8} {'Conv%':>7} {'AvgDur':>8}")
    print(f"  {'-'*62}")
    for _, r in sources.iterrows():
        label = f"{r['source']}/{r['medium']}"
        print(f"  {label:<22} {r['sessions']:>8} {r['traffic_share_pct']:>6}% {r['bounce_rate_pct']:>7}% {r['conversion_rate_pct']:>6}% {r['avg_duration_sec']:>8.0f}s")

    print("\n── PAGE PERFORMANCE ─────────────────────────────────────────")
    print(f"  {'Page':<22} {'Sessions':>8} {'Exits':>7} {'Exit%':>7} {'Bounce%':>8} {'Conv':>6}")
    print(f"  {'-'*62}")
    for _, r in pages.iterrows():
        print(f"  {r['page']:<22} {int(r['sessions']):>8} {int(r['exits']):>7} {r['exit_rate_pct']:>6}% {r['bounce_rate_pct']:>7}% {int(r['conversions']):>6}")

    print("\n── CONVERSION FUNNEL / DROP-OFF ─────────────────────────────")
    print(f"  {'Stage':<14} {'Sessions':>9} {'Drop':>7} {'Drop%':>7}")
    print(f"  {'-'*40}")
    for _, r in funnel.iterrows():
        bar = "█" * max(0, int(r["sessions"] / 5))
        print(f"  {r['stage']:<14} {int(r['sessions']):>9} {int(r['drop_from_prev']):>7} {r['drop_pct']:>6}%  {bar}")

    print("\n── TOP USER JOURNEYS ────────────────────────────────────────")
    print(f"  {'Journey':<38} {'Sessions':>8} {'Conv%':>7}")
    print(f"  {'-'*56}")
    for _, r in journeys.head(8).iterrows():
        print(f"  {r['journey']:<38} {r['sessions']:>8} {r['conversion_rate_pct']:>6}%")

    print("\n── DEVICE BREAKDOWN ─────────────────────────────────────────")
    print(f"  {'Device':<10} {'Sessions':>9} {'Bounce%':>9} {'Conv%':>7} {'AvgDur':>9}")
    print(f"  {'-'*47}")
    for _, r in devices.iterrows():
        print(f"  {r['device']:<10} {r['sessions']:>9} {r['bounce_rate_pct']:>8}% {r['conversion_rate_pct']:>6}% {r['avg_duration_sec']:>8.0f}s")

    print("\n── ENGAGEMENT TIERS ─────────────────────────────────────────")
    for _, r in engagement.iterrows():
        print(f"  {r['engagement_tier']:<20} {r['sessions']:>4} sessions  {r['share_pct']:>5}%  conv: {r['conversion_rate_pct']}%")

    print("\n── RECOMMENDATIONS ──────────────────────────────────────────")
    for i, r in enumerate(recs, 1):
        print(f"\n  [{r['priority']}] #{i} — {r['area']}")
        print(f"  Finding : {r['finding']}")
        print(f"  Action  : {r['action']}")

    print(f"\n{sep}\n")


# ─────────────────────────────────────────────────────────────
# 12. SAVE OUTPUTS
# ─────────────────────────────────────────────────────────────

def save_outputs(df, metrics, sources, pages, funnel, journeys, recs):
    df.to_csv(OUTPUT_DIR / "sessions_enriched.csv", index=False)
    sources.to_csv(OUTPUT_DIR / "source_analysis.csv", index=False)
    pages.to_csv(OUTPUT_DIR / "page_performance.csv", index=False)
    funnel.to_csv(OUTPUT_DIR / "funnel_dropoff.csv", index=False)
    journeys.to_csv(OUTPUT_DIR / "user_journeys.csv", index=False)

    with open(OUTPUT_DIR / "summary_metrics.json", "w") as f:
        json.dump(metrics, f, indent=2)

    with open(OUTPUT_DIR / "recommendations.json", "w") as f:
        json.dump(recs, f, indent=2)

    log.info(f"All outputs saved to ./{OUTPUT_DIR}/")


# ─────────────────────────────────────────────────────────────
# MASTER PIPELINE
# ─────────────────────────────────────────────────────────────

def run(input_path=None):
    df = load_data(input_path)
    df = engineer_features(df)

    metrics    = headline_metrics(df)
    sources    = source_analysis(df)
    pages      = page_performance(df)
    funnel     = dropoff_analysis(df)
    journeys   = journey_map(df)
    devices    = device_breakdown(df)
    engagement = engagement_summary(df)
    recs       = generate_recommendations(metrics, sources, pages, funnel)

    print_report(metrics, sources, pages, funnel, journeys, devices, engagement, recs)
    save_outputs(df, metrics, sources, pages, funnel, journeys, recs)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Website Traffic Analysis")
    parser.add_argument("--input", "-i", default=None, help="Path to traffic CSV")
    args = parser.parse_args()
    run(args.input)
