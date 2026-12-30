# food-housing-spending-share

[![Tests](https://github.com/oganbayril/food-housing-spending-share/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/oganbayril/food-housing-spending-share/actions/workflows/tests.yml)

How much of household spending goes to food, housing and utilities,
across 49 OECD and European countries (48 on the map), 1995-2024.

**Live map: https://food-housing-spending-share.oganbayril.com**

![Essentials share tiers, Europe, 2024](images/map_2024_europe.png)

*The live map has a year slider, Play, World and Europe views, and a hover
for every country. World view: [images/map_2024.png](images/map_2024.png).
Kosovo is in the data but cannot be drawn on the map (see Limitations).*

## The question

What share of household consumption spending goes to food, housing and
utilities, and how does that compare across countries and over time?

Countries are compared against **fixed thresholds**, the same for every
country and year, not against their own past. A country changes tier only if
its share actually crosses a line.

This measures a share of **spending**, not of income. It is not an
affordability or "housing cost overburden" measure (see
[Limitations](#limitations)).

## Data

All figures are official statistics. The Eurostat data was downloaded on
**29 December 2026**, the OECD data on **6 October 2026**. The sources revise
their figures, so a fresh download can give different numbers
([DATA_NOTES.md](DATA_NOTES.md), D23, shows how much one update changed).

| Source | Dataset | Used for |
|---|---|---|
| Eurostat | `nama_10_cp18` (COICOP 2018), `nama_10_co3_p3` (COICOP 1999) | Spending by purpose, 37 European countries |
| OECD | `DSD_NAMAIN10@DF_TABLE5A_T501` (COICOP 2018), `DF_TABLE5_T501` (COICOP 1999) | 11 non-European OECD members, and the UK |
| Eurostat | `ilc_lvho07a` | Housing cost overburden rate (validation) |
| World Bank | `NY.GDP.PCAP.PP.CD` | GDP per capita, PPP (context) |

Each country comes from **one source and one classification version for its
whole series**; sources and versions are never mixed within a country.

### Why the classification (COICOP) matters

Spending is split by purpose using COICOP, which exists in a 1999 and a 2018
version. Eurostat and the OECD are both moving to the 2018 version, but
coverage is split: most EU series in the 1999 version stop in 2022, the USA
is only in the 1999 tables, Japan only in the 2018 ones. The rule used here:
COICOP 2018 where a country has it, otherwise 1999, never both.

Where both versions exist, they mostly agree (median gap 0.2-0.5 points in
recent years), but for a few countries the gap is several points, which is
enough to change a tier. Those countries carry a footnote on the map.

### Why imputed rent matters

"Housing & utilities" includes **imputed rent**: the rent owner-occupiers
would pay for their own home. No money changes hands, but national accounts
count it so that countries with many owners and countries with many tenants
can be compared. It is typically about half of the housing figure. It is the
reason the category is labelled "housing & utilities (incl. imputed rent)"
and never "rent", and why the map shows the imputed-rent share in the hover.
Countries estimate it in different ways (see Limitations).

### The data file

`data/processed/shares.csv` (the same file as the download on the page) has two
rows per country and year: one for food, one for housing & utilities. It starts
before 1995 for some countries and includes the 2025 values published so far.
An empty share means there is no usable figure.

| Column | Meaning |
|---|---|
| `source` | Eurostat or OECD |
| `country_code`, `iso3` | the source's own code (Greece is `EL` at Eurostat) and the ISO-3 code (Kosovo: `XKX`) |
| `year` | calendar year |
| `coicop_version` | classification used for this country: 2018 or 1999 |
| `coicop`, `category` | `CP01` food & non-alcoholic beverages, `CP04` housing & utilities (incl. imputed rent) |
| `spending_mnac`, `total_mnac` | spending on the category and in total, millions of national currency, current prices |
| `share_pct` | the category as a % of total spending |
| `essentials_share` | food plus housing & utilities as a % of total spending (the same value on both rows); the tiers use this |
| `near_tier_boundary` | `True` if `essentials_share` is within 1 point of 35% or 45% |
| `imputed_rent_share_pct` | imputed rent as a % of total spending (housing rows only) |
| `eurostat_pc_tot`, `diff_vs_eurostat` | Eurostat's own published share, and the difference from `share_pct` in points |
| `flag` | `p` provisional, `e` estimated, `b` break in series |
| `frozen_back_data` | `True` for Romania 1995-2009: amounts published, share not used |
| `not_comparable` | `True` for Romania 2010-2017: published, but not comparable with the revised years from 2018 |
| `high_tourism` | `True` where tourist spending lowers the shares by more than 5% |
| `large_version_gap_pts`, `version_gap_note` | largest gap between the two COICOP versions, where it reaches 4 points |

## Method

1. **Essentials share** = (food & non-alcoholic beverages + housing &
   utilities) / total household consumption spending x 100, per country and
   year, in current prices and national currency (a ratio within one country
   does not depend on the currency). Shares are computed from the published
   amounts, not taken from published percentages, so Eurostat and OECD
   countries go through the same calculation; for Eurostat countries the
   result matches Eurostat's own published percentages within rounding.
2. **Tiers**: lower (below 35%), moderate (35% to 45%), higher (45% or
   more). The thresholds, their rationale and the checks below were
   **written down and committed before** the essentials share was computed
   for any country, so they could not be fitted to the results. They were
   kept unchanged afterwards.
3. **Checks fixed in advance**: the distribution and tier counts (with a rule
   that if more than 70% of countries fell in one tier, the thresholds would
   be reviewed; not triggered: 61% when first run, 64% now), rank
   correlations with the overburden rate and with GDP per capita, and two
   boundary checks.
4. **Margins near the thresholds**:
   - *Pre-registered*: the 90th percentile of the gap between COICOP versions
     (2.98 points). Applied to countries whose version gap cannot be
     observed, it flagged 217 of 417 country-years, too many to be useful.
     This result is reported as it ran (October 2026 data).
   - *Post-hoc* (chosen after seeing that result, and labelled as such):
     **±1 point**. It drives the "near a tier boundary" flag on the map
     (242 of 1,353 country-years; 7 countries in 2024).

Every decision, with its reason and the numbers behind it, is logged in
[DATA_NOTES.md](DATA_NOTES.md). Every number there can be reproduced with the
scripts in `src/`.

## Findings

- **Tiers are robust to the classification choice.** 93.0% of country-years
  with data in both COICOP versions keep the same tier in either version
  (860 of 925, 1995-2024).
- **Food falls and housing rises with income.** Across countries, the food
  share falls steeply as GDP per capita rises (rank correlation -0.93 in
  2024) while the housing share rises (+0.54). The two partly cancel, so the
  essentials share falls with income, but less strongly (-0.42).
- **2024**: of 44 countries with data, 14 are in the lower tier, 28 moderate,
  and 2 higher (Czechia, Slovakia). The 35% line sits where
  countries are densest: 6 countries are within 1 point of it.
- **Countries far from the income trend** (2015-2024, compared with
  countries of similar GDP per capita; described, not explained):
  - **Slovakia, Finland and Czechia**: housing & utilities consistently
    well above the trend (by 6-9 points on average). Czechia's figure carries
    a classification caveat: its COICOP versions differ by up to 6.9 points,
    though even the full gap would leave it above the trend. Income explains
    only about 37% of the cross-country differences in housing share, so
    "above the trend" is a weaker statement for housing than for food.
  - **United Kingdom**: food about 5 points below the trend.
- **2020 stands out.** The lower tier shrinks from 20 countries in 2019 to 5,
  and the higher tier grows from 2 to 9. This likely reflects lower spending
  on restaurants, travel and leisure during COVID-19, which makes food,
  housing and utilities a larger share of a smaller total (cause not
  verified). The map notes this on the 2020 and 2021 frames.

## Limitations

- **Imputed rent is estimated differently across countries.** It is 22% of
  housing & utilities in Poland but 72% in Hungary (2022), and its share
  barely relates to home-ownership rates. Removing it would reorder the housing
  ranking substantially. It is kept because it is the standard definition
  and the only one available for every country.
- **Tourist spending is in the total.** Totals cover all spending on a
  country's territory, including by foreign visitors, which lowers the
  shares in tourism-heavy countries. On a residents-only basis a 25% housing
  share would be up to 32% in Croatia and 27-28% in Türkiye, Greece, Portugal
  and Luxembourg. Not adjusted; flagged in the hover for seven countries. Malta
  and Cyprus are probably affected but could not be measured.
- **Provisional data.** Recent years are often provisional and may be
  revised; the hover shows the flag. The OECD publishes no provisional flags
  for some series (e.g. the UK), so the absence of a flag is not evidence
  that a figure is final.
- **Kosovo cannot be shown.** The base map draws Kosovo's territory as part
  of Serbia, so that area shows Serbia's colour and data. Kosovo's own
  figures (2008-2017) are in the data download.
- **The UK is the only European country sourced from the OECD**, because
  Eurostat's UK series ended in 2019 and has since been removed. Where both
  sources published UK figures they differed by about 0.5 points for housing
  and up to 0.9 for food; the cause has not been established, so UK values
  carry this extra uncertainty.
- **Classification revisions.** For Latvia, Czechia and Norway (housing) and
  Montenegro, Bosnia and Herzegovina and Romania (food), the two COICOP
  versions differ by 4+ points in at least one year.
- **Romania is shown from 2018 only.** Eurostat revised Romania from 2018
  onwards but not the years before, so the essentials share would fall from
  51.0% to 39.3% in one year. That drop comes from the revision: the figures
  before it had no such fall. The figures for 1995-2009 also repeat the same
  shares every year.
- **Gaps.** 2024 has data for 44 of 49 countries. 2025 is not shown: outside
  Europe only Canada had published it. Very small countries are hard to see
  on the map.
- **An average hides the typical household.** These are national averages
  of spending shares. They cannot show how the share varies across income
  groups: a country can sit in the moderate tier while many of its
  households spend most of their budget on food, housing and utilities. The
  tiers describe how a country's total spending is split, not how well
  people live.
- **Not an affordability measure.** The tiers correlate only weakly with
  Eurostat's housing cost overburden rate (rank correlation about 0.3), which
  compares housing costs with income and excludes imputed rent.
- **Out of scope on purpose**: healthcare, education, transport and
  income-based measures. "Essentials" here means food, housing and
  utilities only.

## Reproduce

Requires [uv](https://docs.astral.sh/uv/) and Python 3.13 (or
`pip install -r requirements.txt`). The PNG export needs Chrome or Edge.

```bash
uv sync
uv run python src/load_eurostat.py          # Eurostat, both COICOP versions
uv run python src/load_oecd.py              # OECD countries (incl. the UK)
uv run python src/combine_sources.py        # -> data/processed/shares.csv
uv run python src/check_missing_values.py   # gaps, before any plotting
uv run python src/investigate_coicop_versions.py
uv run python src/compare_eurostat_oecd.py
uv run python src/analyze_essentials.py     # tier checks
uv run python src/find_outliers.py
uv run python src/build_map.py              # -> site/index.html, images/*.png
```

Checks (the unit tests cover the calculations; the browser tests serve `site/`
with the production headers and drive Edge and Firefox; Firefox needs `uv run playwright install firefox` once):

```bash
uv run pytest                                  # tiers, shares, version choice, hover text, raw downloads
uv run python tests/browser/test_map_page.py   # CSP, legend, views, zoom/pan limits, page scrolling, redraws, themes, phone taps, link preview
```

GitHub runs the unit tests on every push (`.github/workflows/tests.yml`).

To look at the page locally, serve the folder (opened as a plain file, the
browser does not let it load the map outlines):
`uv run python -m http.server -d site`, then open http://localhost:8000.

Deploying: `bash deploy/upload.sh` uploads the changed files in `site/` with a limited
account and compares checksums (details in `deploy/PLAN.md`). The Caddy site
is `deploy/food-housing.caddy`, installed with vps-infra's `add-site` (the command
is in the file's header).

Processed data is committed (`data/processed/`); raw downloads are not.

## Licence and sources

The code is under the [MIT License](LICENSE). The data is not: it belongs to
the sources and stays under their terms. The shares, tiers and notes were
calculated in this project from the published amounts; the sources did not
review or endorse them.

- Eurostat, `nama_10_cp18`, `nama_10_co3_p3`, `ilc_lvho07a`, `ilc_lvho02`
  ([copyright notice](https://ec.europa.eu/eurostat/help/copyright-notice))
- OECD Data Explorer, annual household final consumption expenditure by purpose
  ([terms and conditions](https://www.oecd.org/en/about/terms-conditions.html))
- World Bank, `NY.GDP.PCAP.PP.CD`
  ([terms of use](https://www.worldbank.org/en/about/legal/terms-of-use-for-datasets))

The fonts in `site/fonts/` are under the SIL Open Font License, Plotly.js is
under the MIT License.
