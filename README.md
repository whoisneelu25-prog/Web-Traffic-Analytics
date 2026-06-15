# 📊 Website Traffic Analysis

Examine website traffic data to understand user behavior. Identifies key metrics — page views, session duration, bounce rates, and drop-off points — and maps user journeys to surface insights that improve engagement.

Reference: [Website Traffic Analysis Tutorial](https://youtu.be/-Y-RQtYLpHM)

---

## 📁 Project Structure

```
web-traffic-analysis/
│
├── data/
│   └── raw/
│       └── traffic_raw.csv              # Raw session-level traffic data
│
├── notebooks/
│   └── traffic_analysis_walkthrough.ipynb  # Step-by-step visual notebook
│
├── scripts/
│   └── traffic_analysis.py              # Full analysis pipeline (CLI)
│
├── outputs/                             # Auto-generated on run
│   ├── sessions_enriched.csv
│   ├── source_analysis.csv
│   ├── page_performance.csv
│   ├── funnel_dropoff.csv
│   ├── user_journeys.csv
│   ├── summary_metrics.json
│   ├── recommendations.json
│   ├── source_performance.png
│   ├── page_performance.png
│   ├── conversion_funnel.png
│   └── device_engagement.png
│
├── .gitignore
├── requirements.txt
└── README.md
```

---

## 🗂 Dataset Columns

| Column | Description |
|---|---|
| `session_id` | Unique session identifier |
| `date` | Session date |
| `source` | Traffic source (google, facebook, email…) |
| `medium` | Channel medium (organic, cpc, social…) |
| `device` | Device type (desktop, mobile, tablet) |
| `landing_page` | First page visited |
| `exit_page` | Last page before leaving |
| `pages_viewed` | Number of pages in session |
| `session_duration_sec` | Session length in seconds |
| `bounced` | 1 = single-page visit, 0 = multi-page |
| `converted` | 1 = completed goal, 0 = did not convert |
| `user_type` | new / returning |

---

## 🔍 Analysis Modules

| Module | What It Reveals |
|---|---|
| **Headline Metrics** | Sessions, pageviews, bounce rate, conversion rate, avg duration |
| **Traffic Sources** | Which channels drive volume vs quality |
| **Page Performance** | Bounce and exit rates per page |
| **Drop-off Funnel** | Where users leave the conversion path |
| **User Journey Map** | Top landing→exit paths with conversion rates |
| **Device Breakdown** | Mobile vs desktop vs tablet behaviour |
| **Engagement Tiers** | Low / Medium / High session engagement split |
| **Recommendations** | Prioritised actions to improve engagement |

---

## 📈 Sample Insights

| Finding | Implication |
|---|---|
| Mobile bounce rate ~2× desktop | Mobile UX needs improvement |
| Email newsletter highest conversion | Invest more in email content |
| 40%+ drop-off at Pricing stage | Pricing page needs CRO work |
| Blog pages drive traffic but 0 conversions | Add CTAs and lead magnets to content |
| Returning users convert 3× more | Focus retention + re-engagement campaigns |

---

## 🚀 Getting Started

```bash
# 1. Clone
git clone https://github.com/YOUR_USERNAME/web-traffic-analysis.git
cd web-traffic-analysis

# 2. Install
pip install -r requirements.txt

# 3. Run pipeline
python scripts/traffic_analysis.py

# With your own data
python scripts/traffic_analysis.py --input data/raw/traffic_raw.csv

# 4. Or open notebook
jupyter notebook notebooks/traffic_analysis_walkthrough.ipynb
```

---

## 🛠 Tech Stack

- **Python 3.11+**
- **pandas** — data wrangling & aggregation
- **numpy** — numerical operations
- **matplotlib / seaborn** — charts
- **Jupyter** — interactive walkthrough

---

## 📚 Reference

Tutorial: [Website Traffic Analysis – YouTube](https://youtu.be/-Y-RQtYLpHM)
