# Business rules

These rules are implemented in `fpa/measures.py` and checked by `tests/test_measures.py`.
The same content is shown in the app on the **Model & rules** page.

## 1. Units and sign convention

* Amounts are in **IDR million**. Cards and charts show **IDR billion** (÷ 1,000).
* Ledger amounts keep their sign: **revenue is positive; rebates, COGS and opex are negative.**
* Operating profit is therefore a plain sum of every line, with no sign flipping.
* Opex is displayed as positive *spend* on cards and charts. Variances are still computed on the signed amounts.

## 2. Variance and favourable / unfavourable

```
variance   = scenario − comparator          (signed ledger amounts)
variance % = variance ÷ |comparator|        (blank if comparator = 0)
```

Because costs are negative, **a positive variance is favourable for every line**.

| Line | Actual | Budget | Variance | Status |
|---|---:|---:|---:|---|
| Net sales | +105 | +100 | +5 | Favourable |
| Net sales | +95 | +100 | −5 | Unfavourable |
| Opex (cost above plan) | −105 | −100 | −5 | Unfavourable |
| Opex (cost below plan) | −95 | −100 | +5 | Favourable |

**Status label.** `Fav` if variance > 0, `Unfav` if variance < 0, `In line` if |variance %| < 1%
(`MATERIALITY` in `measures.py`).

**Headcount is the exception.** FTE variance = actual − comparator, and a positive value
(more people than planned) is **unfavourable**. A negative value costs less but can signal vacancies.

## 3. KPI definitions

| KPI | Definition |
|---|---|
| Gross sales | Sum of GL 4000 |
| Rebates & discounts | Sum of GL 4100 (negative) |
| Net sales | Gross sales + rebates & discounts |
| COGS | Sum of GL 5000 and 5100 (negative) |
| Gross margin | Net sales + COGS. GM % = gross margin ÷ net sales |
| Opex | Sum of GL 6000–6900 (negative) |
| Operating profit | Gross margin + opex. Operating margin = operating profit ÷ net sales |
| Spend per FTE | Period opex of the cost centre ÷ average FTE |

## 4. Time and scenario logic

* **Closed month** = a month that has `Actual` rows. The last closed month per year is derived from the data.
* **YTD** = January through the chosen month. **Single month** = only that month.
  Only closed months can be chosen as the cut-off.
* **Prior year (PY)** = `Actual` of the previous fiscal year, same months.
* **FY outlook** = `Actual` for closed months + `Forecast` for open months. It always covers the full year and ignores the cut-off.
* **Scenario filter** switches pages 2–4 between *Actual* (period selected) and *FY outlook*.
  **Compare to** chooses *Budget* or *Prior year* as the comparator.
* The **Executive summary** ignores both switches: cards always show Actual vs Budget **and** vs Prior year, and the outlook block is always full-year.

## 5. Function filter

The filter keeps the cost centres of the selected functions. Revenue and COGS are booked on cost centre
`CC0000` (function *Product P&L*), so:

* excluding *Product P&L* removes net sales and COGS from the totals;
* the Product portfolio page shows a notice instead of brand data;
* the bridge covers opex only.

An empty selection means all functions.

## 6. Variance bridge

Steps run from baseline operating profit to the selected operating profit.

**Volume-flexed (default)**, per brand with gross sales `GS`, rebate rate `r = rebates ÷ GS`, COGS rate `c = COGS ÷ GS`
(a = selected view, b = baseline):

```
volume_p      = (GS_a − GS_b) × (1 + r_b + c_b)
rebate rate   = Σ GS_a × (r_a − r_b)
COGS rate     = Σ GS_a × (c_a − c_b)
opex          = per function, selected − baseline
```

This is an exact identity: `GS_a(1+r_a+c_a) − GS_b(1+r_b+c_b)` splits into those three terms.
If a brand has no baseline sales (a launch against prior year), `r_b = r_a` and `c_b = c_a`, so the whole
contribution lands in volume.

**As reported.** Gross-sales change per brand, then the raw rebate and COGS line variances, then opex per function.

Both views sum exactly to the operating-profit variance; a test checks this for every filter combination.
The data has no units or prices, so price and mix cannot be separated and gross-sales change is the volume proxy.

## 7. Launch ramp-up

* Month index `M1` = launch month from `dim_product.launch_date`.
* Attainment = actual net sales ÷ budget (plan) net sales.
* *Life to date* uses closed months only. *FY outlook vs plan* = (actual + forecast) ÷ full-year budget.
* The tracker ignores the period filter by design.

## 8. Data model

Star schema built in `fpa/data.py`:

* Dimensions: `dim_date` (generated), `dim_scenario` (generated), `dim_product`, `dim_account`, `dim_cost_center`.
* Facts: `fact_financials` (month × scenario × product × cost centre × account) and `fact_headcount` (month × scenario × cost centre).
* Opex rows carry `product_id = CORP`, which is missing from the source `dim_product`. The model adds it as *Corporate (opex)*.

Data-quality checks run at start-up and are listed on the Model & rules page: grain uniqueness, referential
integrity, nulls, sign convention, fiscal calendar, scenario coverage, forecast/budget line parity and headcount coverage.

## 9. Known limitations

* No unit or price fields: volume is a proxy, price/mix is not separated.
* Opex is not allocated to products, so brand views stop at gross margin.
* No FTE forecast; headcount uses closed months only.
* No data before January 2025, so prior-year comparisons do not exist for FY2025.
* A single forecast version; no forecast history or accuracy tracking.
