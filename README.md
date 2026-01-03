# BTC DCA Halving Cycle Analyzer

A clean Python tool that analyzes Bitcoin halving cycles to identify **optimal DCA (Dollar-Cost Averaging) windows** for accumulation and distribution.

## What It Does

1. Downloads BTC-USD historical data from yfinance
2. Normalizes prices to percentiles within each halving cycle
3. Identifies the **cheapest contiguous months** (pre-halving) for buying
4. Identifies the **most expensive contiguous months** (post-halving) for selling
5. Maps these windows to **real calendar dates** for your next halving

**No predictions. No hype. Just historical patterns.**

## Key Features

- Uses **actual halving dates** (2012, 2016, 2020, 2024)
- Relative month indexing (month 0 = halving month)
- Percentile normalization to compare across cycles
- Cross-cycle aggregation with configurable anchors
- Clear outputs: plots + CSV/Markdown table

## Install

```bash
git clone <your-repo-url>
cd btc-dca-halving
pip3 install -r requirements.txt
```

## Quick Start

```bash
python3 main.py --next-halving 2028-04-20
```

This will:
- Download BTC data (cached in `cache/btc.csv`)
- Analyze 2016 and 2020 halving cycles (default anchors)
- Output optimal BUY/SELL windows
- Save results to `output/` directory

## Example Output

```
✅ BEST BUY WINDOW (Pre-Halving Accumulation)
   Relative months: -34..-28
   Avg percentile: 12.3 (lower = cheaper)
   📅 For next halving (2028-04-20):
      BUY June 2025 – December 2025

✅ BEST SELL WINDOW (Post-Halving Distribution)
   Relative months: 15..21
   Avg percentile: 87.6 (higher = more expensive)
   📅 For reference halving (2024-04-20):
      SELL July 2025 – January 2026
```

## Outputs

All saved to `output/` directory:

1. **DCA_recommendations.csv** - Summary table (CSV)
2. **DCA_recommendations.md** - Summary table (Markdown)
3. **percentile_vs_relative_month.png** - Main analysis plot
4. **heatmap_anchors_vs_relative_months.png** - Cross-cycle validation

## CLI Options

```bash
python3 main.py --next-halving YYYY-MM-DD [OPTIONS]

Required:
  --next-halving DATE       Next halving date (e.g., 2028-04-20)

Optional:
  --window N                Symmetric window size (default: 48 months)
  --buy-window N            BUY window length (default: 7 months)
  --sell-window N           SELL window length (default: 7 months)
  --monthly-mode {close|mean}  Aggregation method (default: close)
  --sell-anchor DATE        Reference halving for SELL mapping (default: 2024-04-20)
  --anchors YEAR [YEAR...]  Halving years to analyze (default: 2016 2020)
  --outdir PATH             Output directory (default: ./output)
  --refresh                 Force download fresh data
```

## Examples

**Standard analysis (2016, 2020 cycles):**
```bash
python3 main.py --next-halving 2028-04-20
```

**Include all cycles (2012, 2016, 2020):**
```bash
python3 main.py --next-halving 2028-04-20 --anchors 2012 2016 2020
```

**Wider window (±60 months):**
```bash
python3 main.py --next-halving 2028-04-20 --window 60
```

**Longer BUY window (12 months):**
```bash
python3 main.py --next-halving 2028-04-20 --buy-window 12
```

**Refresh data:**
```bash
python3 main.py --next-halving 2028-04-20 --refresh
```

## Methodology

1. **Data**: BTC-USD daily prices from yfinance (Adj Close preferred)
2. **Monthly conversion**: Month-end closing prices (or mean)
3. **Relative indexing**: Each halving is month 0; ±48 months by default
4. **Normalization**: Prices → percentiles (0-100) within each cycle
5. **Aggregation**: Mean percentile across selected anchors
6. **Window search**: Find 7-month windows with min/max percentiles
7. **Calendar mapping**: Translate relative months to real dates

## Limitations

- **Historical analysis only** - past performance ≠ future results
- Requires explicit `--next-halving` input (no predictions)
- Default anchors (2016, 2020) exclude 2012 cycle (early BTC, noisy)
- Works best with ≥2 anchors for cross-validation

## Project Structure

```
btc-dca-halving/
├── main.py              # Main script
├── requirements.txt     # Dependencies
├── README.md            # This file
├── .gitignore           # Git exclusions
├── cache/               # Data cache (git-ignored)
│   └── btc.csv
└── output/              # Results (git-ignored)
    ├── DCA_recommendations.csv
    ├── DCA_recommendations.md
    ├── percentile_vs_relative_month.png
    └── heatmap_anchors_vs_relative_months.png
```

## License

MIT - Use at your own risk. Not financial advice.

## Contributing

Issues and PRs welcome. Keep it simple and clean.
