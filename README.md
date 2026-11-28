# Pharma FP&A: Budget vs Actual vs Forecast

An interactive dashboard that answers the question every FP&A team gets at month end:
**why did we miss budget, and what does the full year look like?** It covers a pharma portfolio from company level
down to cost centre, and replaces the monthly manual Excel build.

Built with Python, Dash and Plotly by **Muhammad Zidane Alhalita**.

![Executive summary](docs/img/01-executive-summary.png)

## What it does

| Page | What you get |
|---|---|
| **Executive summary** | YTD net sales, gross margin, opex and operating profit with variance vs budget and vs prior year. A plain-language headline names the biggest drags and offsets. Full-year outlook (actual YTD + forecast) against the FY budget, and a monthly trend. |
| **Variance bridge** | Waterfall from baseline operating profit to the selected view, split into volume per brand, rebate rate, COGS rate and opex per function. Switch between *volume-flexed* and *as reported*. |
| **Product portfolio** | Brand and therapy-area performance, a scorecard, and a launch ramp-up tracker that plots net sales by month since launch against plan. |
| **Cost center drill-down** | Heatmap of variance by cost centre × GL account (click a cell for its monthly trend), headcount (FTE actual vs budget) and a cost centre scorecard with spend per FTE. |
| **Model & rules** | The star schema, KPI definitions, sign convention, filter rules and live data-quality checks. |

**Filters** (apply to every page): fiscal year, through-month, YTD or single month, scenario (Actual or FY outlook),
comparison (Budget or prior year) and function. **Export**: *Detail CSV* (row-level data behind the view) and *P&L CSV*
(P&L lines with variances).

More pages: [Variance bridge](docs/img/02-variance-bridge.png) ·
[Product portfolio](docs/img/03-product-portfolio.png) ·
[Cost center drill-down](docs/img/04-cost-center-drilldown.png) ·
[Model & rules](docs/img/05-model-and-rules.png)

## What the sample data shows

Run on the included data (actuals through October 2026):

* YTD operating profit is IDR 78.4 bn, 14.8% below budget but 21.0% above last year.
* The largest drags are the Lumeo launch (74% of plan to date), Cardiva and Slimara; Hemoprax and R&D opex offset part of it.
* Full-year outlook is IDR 103.3 bn against a budget of IDR 121.8 bn.
* On the heatmap, Marketing for Diabetes & Obesity (account 6100) is the largest single overspend.

## Business rules in one minute

* Ledger signs are kept: revenue positive, deductions and costs negative. Operating profit is a plain sum.
* **Variance = scenario − comparator**, so a positive variance is favourable for every line, costs included.
  Headcount is the one exception (more FTE than plan is unfavourable).
* Status is *In line* when |variance %| < 1%.
* FY outlook = Actual for closed months + Forecast for open months.

Full definitions, the bridge maths and limitations: [`docs/business_rules.md`](docs/business_rules.md).

## Data model

Star schema built in memory from the five CSVs in `data/`:

```
dim_date   dim_scenario   dim_product   dim_account   dim_cost_center
      \          |             |             |            /
        fact_financials  (month × scenario × product × cost centre × account)
        fact_headcount   (month × scenario × cost centre)
```

Data-quality checks run at start-up (grain, referential integrity, signs, calendar, scenario coverage,
forecast/budget parity) and are shown in the app.

## Project structure

```
app.py                 Dash app, filter bar, navigation, CSV export
pages/                 One module per page (Dash multi-page)
fpa/data.py            Star schema and data-quality checks
fpa/measures.py        KPIs, variance, bridge, portfolio, cost centre and headcount logic (no Dash imports)
fpa/charts.py          Plotly figures
fpa/ui.py, fmt.py      UI components and number formatting
assets/style.css       Styling
data/                  Source CSVs (IDR million)
tests/                 pytest suite
docs/business_rules.md Business rules
render.yaml            Render Blueprint
```

## Run locally

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python app.py                      # http://localhost:8050
```

Run the tests:

```bash
pip install -r requirements-dev.txt
pytest -q
```

The suite checks reference numbers against the raw CSVs, the favourable/unfavourable convention, and that the bridge
reconciles to the operating-profit variance for every combination of filters.

## Deploy

### 1. Push to GitHub

```bash
git init
git add .
git commit -m "Pharma FP&A dashboard"
git branch -M main
git remote add origin https://github.com/<your-username>/pharma-fpa-dashboard.git
git push -u origin main
```

### 2. Deploy to Render

**Option A, Blueprint (recommended).** In Render choose **New → Blueprint**, connect the repository and apply.
`render.yaml` already sets the build and start commands.

**Option B, manual.** **New → Web Service**, connect the repository, then set:

| Setting | Value |
|---|---|
| Runtime | Python 3 |
| Build command | `pip install -r requirements.txt` |
| Start command | `gunicorn app:server --workers 1 --threads 4 --timeout 120 --bind 0.0.0.0:$PORT` |
| Environment variable | `PYTHON_VERSION` = `3.12.3` |

Render gives you a public URL when the first deploy finishes. On the free plan the service sleeps after
inactivity, so the first request can take about a minute.

### Using your own data

Replace the CSVs in `data/` keeping the same columns. Opex rows with `product_id = CORP` and revenue/COGS rows on
`CC0000` are expected. Years, closed months and the forecast window are derived from the data, and the
data-quality checks on the Model & rules page will tell you if something does not line up.

## Notes and limitations

* No unit or price fields, so volume is proxied by gross-sales change and price/mix is not separated.
* Opex is not allocated to products, so brand views stop at gross margin.
* No FTE forecast; headcount uses closed months only.
* Fonts load from Google Fonts. Without internet the app falls back to system fonts.

## Author

Muhammad Zidane Alhalita · MIT License
