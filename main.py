#!/usr/bin/env python3
"""
BTC DCA Halving Cycle Analyzer
Finds optimal buy/sell windows based on historical halving cycles.
"""

import argparse
import os
from datetime import datetime, timedelta
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import yfinance as yf

# Halving dates (UTC)
HALVING_DATES = [
    "2012-11-28",
    "2016-07-09",
    "2020-05-11",
    "2024-04-20",
]


def download_btc_data(cache_file, refresh=False):
    """Download BTC-USD data from yfinance with simple caching."""
    if not refresh and os.path.exists(cache_file):
        print(f"📂 Loading cached data from {cache_file}")
        df = pd.read_csv(cache_file, index_col=0, parse_dates=True)
        return df

    print("📥 Downloading BTC-USD from yfinance...")
    ticker = yf.Ticker("BTC-USD")
    df = ticker.history(period="max")

    # Use Adj Close if available, else Close
    if "Adj Close" in df.columns and not df["Adj Close"].isna().all():
        df["Price"] = df["Adj Close"]
    else:
        df["Price"] = df["Close"]

    df = df[["Price"]].dropna()

    # Ensure UTC timezone
    if df.index.tz is None:
        df.index = df.index.tz_localize("UTC")
    else:
        df.index = df.index.tz_convert("UTC")

    print(f"✅ Downloaded {len(df)} days of data ({df.index[0].date()} to {df.index[-1].date()})")

    # Save cache
    df.to_csv(cache_file)
    print(f"💾 Cached to {cache_file}")

    return df


def to_monthly(df, mode="close"):
    """Convert daily data to monthly."""
    if mode == "close":
        monthly = df.resample("M").last()
    elif mode == "mean":
        monthly = df.resample("M").mean()
    else:
        raise ValueError(f"Unknown mode: {mode}")

    return monthly.dropna()


def build_relative_index(monthly_df, halving_dates, window, anchors):
    """Build relative month index around halving dates."""
    halving_dates = [pd.Timestamp(d, tz="UTC") for d in halving_dates]

    # Filter anchors
    if anchors:
        halving_dates = [d for d in halving_dates if d.year in anchors]

    print(f"\n📊 Using anchors: {[d.year for d in halving_dates]}")

    records = []

    for halving_date in halving_dates:
        # Create window around halving
        for k in range(-window, window + 1):
            target_date = halving_date + pd.DateOffset(months=k)

            # Find closest monthly data point
            if target_date not in monthly_df.index:
                # Find nearest month
                idx = monthly_df.index.get_indexer([target_date], method="nearest")[0]
                if idx >= 0 and idx < len(monthly_df):
                    actual_date = monthly_df.index[idx]
                    price = monthly_df.iloc[idx]["Price"]
                else:
                    continue
            else:
                price = monthly_df.loc[target_date, "Price"]

            records.append({
                "anchor": halving_date.year,
                "relative_month": k,
                "date": actual_date if target_date not in monthly_df.index else target_date,
                "price": price
            })

    df_rel = pd.DataFrame(records)
    print(f"✅ Built relative index: {len(df_rel)} data points")

    return df_rel, halving_dates


def normalize_to_percentiles(df_rel):
    """Normalize prices to percentiles within each anchor's window."""
    records = []

    for anchor in df_rel["anchor"].unique():
        anchor_data = df_rel[df_rel["anchor"] == anchor].copy()

        # Calculate percentile rank within this anchor's window
        anchor_data["percentile"] = anchor_data["price"].rank(pct=True) * 100

        records.append(anchor_data)

    df_norm = pd.concat(records, ignore_index=True)

    return df_norm


def aggregate_by_relative_month(df_norm):
    """Aggregate percentiles by relative month across anchors."""
    agg = df_norm.groupby("relative_month").agg(
        mean_percentile=("percentile", "mean"),
        median_percentile=("percentile", "median"),
        N=("percentile", "count")
    ).reset_index()

    return agg


def find_best_window(agg, direction, window_length, k_range):
    """Find best contiguous window."""
    k_min, k_max = k_range
    valid_data = agg[(agg["relative_month"] >= k_min) &
                     (agg["relative_month"] <= k_max)].copy()

    if len(valid_data) < window_length:
        return None, []

    results = []

    for i in range(len(valid_data) - window_length + 1):
        window_data = valid_data.iloc[i:i+window_length]
        k1 = window_data["relative_month"].min()
        k2 = window_data["relative_month"].max()
        avg_percentile = window_data["mean_percentile"].mean()

        results.append({
            "k1": k1,
            "k2": k2,
            "avg_percentile": avg_percentile,
            "window_data": window_data
        })

    # Sort by percentile (ascending for BUY, descending for SELL)
    if direction == "buy":
        results.sort(key=lambda x: x["avg_percentile"])
    else:
        results.sort(key=lambda x: x["avg_percentile"], reverse=True)

    best = results[0] if results else None
    alternatives = results[1:4] if len(results) > 1 else []

    return best, alternatives


def map_to_calendar(k1, k2, next_halving):
    """Map relative months to calendar dates."""
    next_halving = pd.Timestamp(next_halving, tz="UTC")

    start_date = next_halving + pd.DateOffset(months=k1)
    end_date = next_halving + pd.DateOffset(months=k2 + 1) - timedelta(days=1)

    return start_date, end_date


def format_date_range(start_date, end_date):
    """Format date range as 'Month-Year to Month-Year'."""
    return f"{start_date.strftime('%B %Y')} – {end_date.strftime('%B %Y')}"


def plot_mean_percentile(agg, buy_window, sell_window, outdir):
    """Plot 1: Mean percentile vs relative month."""
    plt.figure(figsize=(14, 6))

    plt.plot(agg["relative_month"], agg["mean_percentile"],
             marker="o", linewidth=2, markersize=4, color="#2E86AB")

    plt.axvline(0, color="black", linestyle="--", linewidth=1.5, alpha=0.7, label="Halving (k=0)")

    if buy_window:
        k1, k2 = buy_window["k1"], buy_window["k2"]
        plt.axvspan(k1, k2, color="green", alpha=0.2, label=f"Best BUY ({k1}..{k2})")

    if sell_window:
        k1, k2 = sell_window["k1"], sell_window["k2"]
        plt.axvspan(k1, k2, color="red", alpha=0.2, label=f"Best SELL ({k1}..{k2})")

    plt.xlabel("Relative Month (0 = Halving)", fontsize=12)
    plt.ylabel("Mean Percentile (0=cheapest, 100=most expensive)", fontsize=12)
    plt.title("BTC Price Percentile vs Halving Cycle Phase", fontsize=14, fontweight="bold")
    plt.legend(loc="best")
    plt.grid(True, alpha=0.3)
    plt.tight_layout()

    outfile = outdir / "percentile_vs_relative_month.png"
    plt.savefig(outfile, dpi=150)
    print(f"📊 Plot 1 saved: {outfile}")
    plt.close()


def plot_heatmap(df_norm, outdir):
    """Plot 2: Heatmap of percentiles (anchors × relative months)."""
    pivot = df_norm.pivot_table(
        values="percentile",
        index="anchor",
        columns="relative_month",
        aggfunc="mean"
    )

    plt.figure(figsize=(16, 5))
    plt.imshow(pivot, aspect="auto", cmap="RdYlGn_r", interpolation="nearest")
    plt.colorbar(label="Percentile (0=cheapest, 100=most expensive)")

    plt.xlabel("Relative Month (0 = Halving)", fontsize=12)
    plt.ylabel("Halving Anchor Year", fontsize=12)
    plt.title("BTC Price Percentiles Across Halving Cycles", fontsize=14, fontweight="bold")

    plt.yticks(range(len(pivot.index)), pivot.index)

    # Add vertical line at k=0
    halving_col = list(pivot.columns).index(0) if 0 in pivot.columns else None
    if halving_col is not None:
        plt.axvline(halving_col, color="white", linestyle="--", linewidth=2, alpha=0.8)

    plt.tight_layout()

    outfile = outdir / "heatmap_anchors_vs_relative_months.png"
    plt.savefig(outfile, dpi=150)
    print(f"📊 Plot 2 saved: {outfile}")
    plt.close()


def save_recommendations(buy_window, sell_window, next_halving, sell_anchor, outdir):
    """Save DCA recommendations table."""
    rows = []

    if buy_window:
        k1, k2 = buy_window["k1"], buy_window["k2"]
        start, end = map_to_calendar(k1, k2, next_halving)
        rows.append({
            "Strategy": "BUY",
            "Relative_Months": f"{k1}..{k2}",
            "Calendar_Months": format_date_range(start, end),
            "Avg_Percentile": f"{buy_window['avg_percentile']:.1f}",
            "Interpretation": "Accumulation (historically cheapest)"
        })

    if sell_window:
        k1, k2 = sell_window["k1"], sell_window["k2"]
        start, end = map_to_calendar(k1, k2, sell_anchor)
        rows.append({
            "Strategy": "SELL",
            "Relative_Months": f"{k1}..{k2}",
            "Calendar_Months": format_date_range(start, end),
            "Avg_Percentile": f"{sell_window['avg_percentile']:.1f}",
            "Interpretation": "Distribution (historically most expensive)"
        })

    df = pd.DataFrame(rows)

    # Save CSV
    csv_file = outdir / "DCA_recommendations.csv"
    df.to_csv(csv_file, index=False)
    print(f"📄 CSV saved: {csv_file}")

    # Save Markdown
    md_file = outdir / "DCA_recommendations.md"
    with open(md_file, "w") as f:
        f.write("# BTC DCA Recommendations Based on Halving Cycles\n\n")
        f.write(df.to_markdown(index=False))
        f.write("\n")
    print(f"📄 Markdown saved: {md_file}")

    return df


def main():
    parser = argparse.ArgumentParser(description="BTC DCA Halving Cycle Analyzer")
    parser.add_argument("--window", type=int, default=48,
                        help="Symmetric window size around halving (months)")
    parser.add_argument("--buy-window", type=int, default=7,
                        help="Length of BUY window (months)")
    parser.add_argument("--sell-window", type=int, default=7,
                        help="Length of SELL window (months)")
    parser.add_argument("--monthly-mode", choices=["close", "mean"], default="close",
                        help="Monthly aggregation method")
    parser.add_argument("--next-halving", required=True,
                        help="Next halving date (YYYY-MM-DD)")
    parser.add_argument("--sell-anchor", default="2024-04-20",
                        help="Reference halving for SELL window mapping")
    parser.add_argument("--outdir", default="./output",
                        help="Output directory")
    parser.add_argument("--refresh", action="store_true",
                        help="Force refresh data cache")
    parser.add_argument("--anchors", type=int, nargs="*", default=[2016, 2020],
                        help="Halving years to use as anchors")

    args = parser.parse_args()

    # Setup
    outdir = Path(args.outdir)
    outdir.mkdir(parents=True, exist_ok=True)

    cache_dir = Path("cache")
    cache_dir.mkdir(exist_ok=True)
    cache_file = cache_dir / "btc.csv"

    print("=" * 80)
    print("🚀 BTC DCA HALVING CYCLE ANALYZER")
    print("=" * 80)

    # 1. Download data
    df_daily = download_btc_data(cache_file, refresh=args.refresh)

    # 2. Convert to monthly
    print(f"\n📅 Converting to monthly ({args.monthly_mode} mode)...")
    df_monthly = to_monthly(df_daily, mode=args.monthly_mode)
    print(f"✅ {len(df_monthly)} monthly data points")

    # 3. Build relative index
    df_rel, anchors = build_relative_index(
        df_monthly, HALVING_DATES, args.window, args.anchors
    )

    # 4. Normalize to percentiles
    print("\n📈 Normalizing to percentiles within each cycle...")
    df_norm = normalize_to_percentiles(df_rel)

    # 5. Aggregate by relative month
    print("📊 Aggregating across anchors...")
    agg = aggregate_by_relative_month(df_norm)
    print(f"✅ Aggregated data for {len(agg)} relative months")

    # Print coverage
    print("\n📋 Data coverage by relative month:")
    print(agg[["relative_month", "mean_percentile", "N"]].head(10).to_string(index=False))
    print("...")
    print(agg[["relative_month", "mean_percentile", "N"]].tail(10).to_string(index=False))

    # 6. Find best windows
    print("\n🔍 Finding optimal windows...")

    buy_window, buy_alts = find_best_window(
        agg, "buy", args.buy_window, (-args.window, -1)
    )

    sell_window, sell_alts = find_best_window(
        agg, "sell", args.sell_window, (1, args.window)
    )

    # 7. Print results
    print("\n" + "=" * 80)
    print("📊 RESULTS")
    print("=" * 80)

    if buy_window:
        k1, k2 = buy_window["k1"], buy_window["k2"]
        start, end = map_to_calendar(k1, k2, args.next_halving)
        print(f"\n✅ BEST BUY WINDOW (Pre-Halving Accumulation)")
        print(f"   Relative months: {k1}..{k2}")
        print(f"   Avg percentile: {buy_window['avg_percentile']:.1f} (lower = cheaper)")
        print(f"   📅 For next halving ({args.next_halving}):")
        print(f"      BUY {format_date_range(start, end)}")

        if buy_alts:
            print(f"\n   Alternative BUY windows:")
            for i, alt in enumerate(buy_alts[:3], 1):
                print(f"   {i}. Months {alt['k1']}..{alt['k2']}, "
                      f"percentile {alt['avg_percentile']:.1f}")

    if sell_window:
        k1, k2 = sell_window["k1"], sell_window["k2"]
        start, end = map_to_calendar(k1, k2, args.sell_anchor)
        print(f"\n✅ BEST SELL WINDOW (Post-Halving Distribution)")
        print(f"   Relative months: {k1}..{k2}")
        print(f"   Avg percentile: {sell_window['avg_percentile']:.1f} (higher = more expensive)")
        print(f"   📅 For reference halving ({args.sell_anchor}):")
        print(f"      SELL {format_date_range(start, end)}")

        if sell_alts:
            print(f"\n   Alternative SELL windows:")
            for i, alt in enumerate(sell_alts[:3], 1):
                print(f"   {i}. Months {alt['k1']}..{alt['k2']}, "
                      f"percentile {alt['avg_percentile']:.1f}")

    # 8. Save outputs
    print("\n" + "=" * 80)
    print("💾 SAVING OUTPUTS")
    print("=" * 80)

    save_recommendations(buy_window, sell_window, args.next_halving, args.sell_anchor, outdir)
    plot_mean_percentile(agg, buy_window, sell_window, outdir)
    plot_heatmap(df_norm, outdir)

    print("\n✅ Done! Check the output directory for results.")
    print("=" * 80)


if __name__ == "__main__":
    main()
