# Data notes

Data-quality issues found along the way: what was found, what was decided,
and why. Raw material for the README limitations section.

**Two data releases:** D1 to D21 describe the October 2026 data, and their
numbers are kept as they were when each decision was made. D23 lists what the
December 2026 Eurostat data changed. "Missing values" and "Limitations" are current.

The numbers can be reproduced with the script named in each section (outputs in
`data/processed/checks/`, current data; for October, the same files in git
history before D23). Decisions are applied in code through
`src/decisions.py`.

## Decisions

### D1. COICOP version: prefer 2018, fall back to 1999, never mix within a country
*Script: `src/investigate_coicop_versions.py`*

Eurostat and the OECD both publish consumption by purpose in two
classifications:

| | COICOP 1999 | COICOP 2018 |
|---|---|---|
| Eurostat | `nama_10_co3_p3` (most EU countries stop at 2022) | `nama_10_cp18` (to 2024/2025, latest revisions) |
| OECD | `DSD_NAMAIN10@DF_TABLE5_T501` | `DSD_NAMAIN10@DF_TABLE5A_T501` |

Rule:
- COICOP 2018 if a country is in it, otherwise 1999.
- One version per country for its whole series. A switch between versions
  inside a series would show up on the map as a jump that is not real.
- `coicop_version` column records which one each row comes from.

Result (Eurostat): 31 countries on 2018; AL, IS, LT, MK, NO, UK, XK on 1999.
*Since December 2026 AL and NO are on 2018, and the UK is gone (D23).*
Result (OECD): ISR, JPN, KOR on 2018; AUS, CAN, CHL, COL, CRI, MEX, NZL, USA
on 1999.

Exception: **Lithuania uses 1999** (1995-2023), because its 2018 series only
covers 2020-2024.

Why not prefer 1999 (the original plan, chosen because it matched Eurostat):
Eurostat itself has moved to 2018, and the 1999 data ends in 2022 for most
countries.

### D2. Uncertainty margin from the version choice
Gap between the two versions' shares where both exist (Eurostat, 890
country-years, Romania's frozen years excluded), in percentage points:

| Period | Food: median | Food: 90th pct | Food: max | Housing: median | Housing: 90th pct | Housing: max |
|---|---|---|---|---|---|---|
| Before 2015 | 0.03 | 1.11 | 6.29 (ME 2006) | 0.13 | 1.50 | 6.95 (RO 2013) |
| 2015 onwards | 0.21 | 1.14 | 4.37 (ME 2023) | 0.30 | 2.76 | 7.57 (RO 2016) |
| 2020 onwards | 0.24 | 1.24 | 4.37 (ME 2023) | 0.33 | 2.31 | 7.11 (RO 2020) |

The gap is larger in recent years, which is what the map will mostly show.
Typical gap (median): about 0.2-0.3 points. Worst case: about 4 points for
food, about 7 for housing. Largest housing gaps by country: RO, CZ (6.9),
LV (6.2), MT (3.3), EE (3.2). For CZ and LV the totals themselves differ by
3-7%, so this is a revision of the national accounts, not only the
reclassification.

OECD side: Israel is the only OECD-sourced country in both OECD versions;
its gap is small (food max 0.27, housing max 0.60 points).

**Worst cases (4+ points), candidates for hover footnotes**
(`data/processed/checks/coicop_versions_large_gaps.csv`). All five countries
use COICOP 2018 on the map; the gap can only be measured up to 2022, where
the 1999 data ends.

| Country | Measure | Years with a 4+ point gap | Largest |
|---|---|---|---|
| Latvia | housing | 2003-2008, 2012-2022 (17 years) | 6.24 (2007) |
| Romania | housing | 2013-2022 (10 years) | 7.57 (2016) |
| Czechia | housing | 2020-2022 | 6.86 (2022) |
| Montenegro | food | 2006, 2007, 2009, 2011, 2012, 2014, 2019, 2023 | 6.29 (2006) |
| Bosnia and Herzegovina | food | 2005, 2008, 2009 | 4.22 (2009) |

Tier boundary check (`src/tier_checks.py`; rules fixed in D14, results in
D15):
1. Country-years in both versions whose 1999 and 2018 values fall in
   different tiers (direct test).
2. Country-years with only one version that lie within the margin of a tier
   boundary (margin borrowed from the table above).

### D3. Romania 1995-2009 treated as missing
In `nama_10_cp18`, Romania's food and housing shares are identical every year
from 1995 to 2009 (25.68% and 26.16%): the back-years were estimated by
holding the spending structure fixed, not measured. These 15 years keep their
published values in the processed file, but have no share
(`frozen_back_data = True`). Romania's map series starts in 2010. Filling the
gap from the 1999 version would mix versions within a country (D1).
*Since December 2026 the map series starts in 2018 (D23).*

### D4. Housing keeps imputed rent, and says so
Label: **"Housing & utilities (incl. imputed rent)"**. The imputed-rent share
of total spending is stored (`imputed_rent_share_pct`) for the hover.

Why keep it, despite issue L1 below:
- It is the standard national-accounts definition, and the only one
  available for CH and TR.
- Without it, owners' housing costs almost vanish: mortgage payments are not
  consumption at all, so only utilities and repairs would remain.

### D5. Tourism: shares not adjusted, hover note instead
Countries where tourist spending lowers shares by more than 5% (L2 below) get
a hover note (`high_tourism = True`): HR, EL, PT, LU, IS, ES. Not adjusted,
because there is no residents-only breakdown by category, and adjusting would
mix sources.
*Since 30 December 2026 also TR, which the script had left out by mistake (D24).*

### D6. Provisional values and series breaks: shown, marked in the hover
Values flagged `p` (provisional, 59 rows in `shares.csv`), `e` (estimated, 8:
Albania 1995, Costa Rica 2022-2024) or `b` (break in series, 4: Austria 2022,
Belgium 2009) are kept as published. The `flag`
column carries the flag into the hover. A share takes the category's flag, or
the total's flag if the category has none: the share is provisional if either
part is.

Why not use only the last fully confirmed year: countries confirm at
different times, so one "confirmed" year would be several years old and hide
the most recent data. The year slider shows every year anyway.

### D7. Country codes converted to ISO-3
Eurostat codes Greece `EL` and the UK `UK` (ISO: `GR`, `GB`). The OECD and
Plotly use ISO-3 (`GRC`, `GBR`). A hand-written lookup in
`src/country_codes.py` does the conversion (pycountry does not know
`EL`/`UK`). Kosovo (`XK`) has no official ISO code; it is mapped to `XKX`
(used by the EU and World Bank). Plotly's map cannot draw it (L4). EU and euro-area aggregates are excluded because they are not
countries.

### D8. Shares computed from current-price national-currency values
`share = category (CP_MNAC) / TOTAL (CP_MNAC) * 100`, calendar years.
Eurostat also publishes the share (`PC_TOT`), but the OECD data has no
equivalent, so computing it ourselves keeps one method for all countries.
Cross-check: 2,272 shares compared with `PC_TOT`, all within rounding except
Montenegro 2007 housing (11.850 vs 11.8, exactly on the rounding edge).

### D9. Missing values kept visible; time range 1995-2024, map opens on 2024
The processed files have a row for every country x year x category, so gaps
show up as empty rows instead of disappearing.

- Start: 1995, when (almost) every country starts reporting. Earlier years
  exist for a few countries only and are kept in the files.
- End: the year slider stops at **2024** and the map opens on it. 2025 is
  left out of the slider because only 18 of 38 European countries (17 from
  Eurostat, plus the UK) had published it (October 2026): the map would look half empty, and the
  countries present would not be a random sample. 2025 values stay in the
  processed files. *Checked again in December 2026: still left out, for another
  reason (D23).* (`MAP_LAST_YEAR`, `MAP_DEFAULT_YEAR` in `decisions.py`.)

### D10. One source per country: Eurostat first, OECD for the rest
`source` column: "Eurostat" or "OECD". Eurostat covers 37 European countries;
the OECD covers 12: the 11 OECD members Eurostat does not have (AUS, CAN,
CHL, COL, CRI, ISR, JPN, KOR, MEX, NZL, USA) plus the UK (D12). Same version rule (D1) and the same share
calculation (`src/shares.py`). `src/combine_sources.py` stops with an error if
a country ever appears in both sources. Countries in the OECD tables that are
not OECD members (Brazil, Hong Kong, Russia, ...) are out of scope.

OECD details:
- Values are millions of national currency (checked: `UNIT_MULT` = 6, unit
  `XDC`), current prices, transaction `P31DC` (domestic concept, same as
  Eurostat).
- OECD status codes are converted to Eurostat-style flags: `P` -> `p`,
  `E` -> `e`, `B` -> `b`, `A` (normal) -> no flag.
- 13 empty placeholder rows (series listed with no observations: CHE, JPN,
  NOR, TUR) are dropped.

### D11. Eurostat vs OECD where both publish: sources not mixed
*Script: `src/compare_eurostat_oecd.py`*

26 Eurostat countries are also in the OECD tables. Compared within the same
COICOP version:
- **20 match within rounding** (0.05 points) in every overlapping year (21 with
  Iceland, below).
- **UK: does not match.** 49 of 50 values differ; food by up to 0.89 points
  (2015), housing by about 0.5 points in most years. The totals differ by
  0.5-0.8%. **The cause is not verified.** One possible explanation is that
  Eurostat's UK series is an older vintage that stopped being updated after
  2019 while the OECD's was revised later, but nobody has checked this, so
  it must not be stated as the reason.
- **Austria** 2022-2024 housing (up to 0.24, Eurostat flags a series break
  in 2022), **Turkey** 2024 (housing 0.68), **Lithuania** 2022-2023 (up to
  0.08): small differences in recent years only, likely revisions published
  at different times.
- **Poland**: 2000-2009 (housing, up to 0.23) and 2024 (food 0.18, housing
  0.28). Eurostat revised Poland on 6 October 2026, the day of the download.
  The version comparison (D2) used files from 5 October; its results are the
  same with either file.
- **Norway**: no OECD data at all (only an empty placeholder).
- **Iceland**: matches exactly, but the OECD has no years Eurostat lacks.

Extra years: the **UK is the only country where the OECD has years Eurostat
does not (2020-2025)**. Because the UK does not match within rounding, the
OECD years are not appended to the Eurostat series: that would mix two
sources within one series. See D12 for what was decided instead.

### D12. The UK's whole series comes from the OECD
Decided: the UK is taken entirely from the OECD (1995-2025), not from
Eurostat (which ends in 2019). One source for the whole series, so nothing
is mixed. (`SOURCE_OVERRIDES` in `decisions.py`. `combine_sources.py` drops
a Eurostat UK series if there is one.)
*Since December 2026 Eurostat no longer publishes the UK, so
`eurostat_shares.csv` has no UK rows any more (D23).*

Confirmed before mapping:
- **COICOP version: 1999.** The UK is not in the OECD's 2018 table, so 1999
  covers the whole series. Food and housing shares exist for all 31 years,
  with imputed rent.
- **Concept: domestic** (`P31DC`, "residents and non-residents on the
  territory"), the same as Eurostat's totals. `load_oecd.py` now stops with
  an error if any OECD row uses another transaction.
- No OECD status flags on any UK value (none marked provisional, including
  2024-2025). **The absence of a flag is not evidence that the figures are
  final**: the OECD simply publishes none for this series, and recent years
  may still be revised. (Also stated in the README.)

Caveats:
- **The UK is the only European country sourced from the OECD.** The `source`
  column marks it, for the hover.
- **Extra uncertainty for the UK only:** where Eurostat and the OECD both
  publish UK figures (1995-2019) they differ by about **0.5 points for
  housing and up to 0.9 points for food**, with no verified cause. Treat UK
  values as carrying this extra margin on top of the version margin (D2).
- The UK's shares cannot be cross-checked against Eurostat's published
  `PC_TOT`, unlike the other European countries.

### D13. Hover footnotes for the largest version gaps
Countries and measures where the COICOP 1999 and 2018 versions differ by 4+
points in at least one year (table in D2) carry the largest gap in
`large_version_gap_pts` and a footnote text in `version_gap_note`:
"Older (COICOP 1999) and current (COICOP 2018) figures for this country
differ by up to X points (gap measured up to 2022)."
Latvia housing (6.24), Romania housing (7.57), Czechia housing (6.86),
Montenegro food (6.29), Bosnia and Herzegovina food (4.22).
*Since December 2026: Norway housing (6.81) added, Romania food (5.80) instead
of housing (D23).*

The footnote applies to **every year** of that country and measure, not only
the years where a 4+ gap was measured. Why: the gap can only be measured up
to 2022 (where the 1999 data ends), and for Latvia, Romania and Czechia it is
still above 4 points in 2022, so there is no reason to assume it closed in
2023-2024, the years the map opens on.

### D14. Tiers: rationale and provisional thresholds (set before computing)
Written down and committed **before** any `essentials_share` value was
computed, so the thresholds cannot have been fitted to the results. (The
only shares seen beforehand were the 2022 test sample of five countries in
step 2, and separate food/housing shares during the version checks; the
combined essentials share had not been computed for any country.)

Measure: **`essentials_share` = (food CP01 + housing & utilities CP04) as a
% of total household consumption spending**, per country and year.

Thresholds (**provisional**):

| Tier | essentials_share |
|---|---|
| Lower | below 35% |
| Moderate | 35% to 45% |
| Higher | above 45% |

Rationale:
- **Fixed thresholds, the same for every country and year.** The project
  benchmarks countries against a common yardstick, not against their own
  past, so a country moves tier only if its share actually crosses a line.
- **Neutral labels** (lower / moderate / higher), not "good / bad": a higher
  share is not by itself a problem (it also reflects imputed rent, prices,
  and what else households spend on), and the measure is a share of
  spending, not of income.
- **Round numbers, proposed by the project owner.** They are not taken from
  an external standard; that is why they are provisional and are checked
  against the data below before use.
- **Boundaries:** exactly 35.0 counts as moderate and exactly 45.0 as higher
  (a share at or above a threshold moves up a tier).

Checks fixed in advance (results in the next section):
1. Distribution of `essentials_share`, 2024 and all map years (1995-2024),
   with tier counts. **Rule: if more than 70% of countries fall in one tier
   in 2024, the thresholds are not changed automatically; the numbers go to
   the project owner to decide.**
2. Rank (Spearman) correlation with Eurostat's housing cost overburden rate
   (`ilc_lvho07a`, total population), where both exist. External check: a
   tier meant to say "essentials weigh heavily" should not run against the
   share of people overburdened by housing costs.
3. Rank correlation with GDP per capita (World Bank, PPP, current
   international $; one source covering all 49 countries including Kosovo).
   Context: richer countries are expected to spend a smaller share on food.
4. Boundary check (`src/tier_checks.py`):
   - Type 1: country-years in both COICOP versions whose essentials tier
     differs between versions.
   - Type 2: countries with no observable version gap, whose value is
     within the margin of a threshold. Margin: the 90th percentile of the
     essentials version gap from 2020 onwards; for the UK, plus its largest
     Eurostat-vs-OECD essentials difference (D12).

### D15. Tier check results (thresholds unchanged, still provisional)
*Script: `src/analyze_essentials.py` (run after D14 was committed)*

**1. Distribution.** 2024: 44 countries, median 36.8%, middle half
33.8-39.9%, range 25.4% (USA) to 50.2% (Romania). All map years (1,361
country-years): median 37.1%, range 24.6-61.9%; the highest values are from
the 1990s-2000s in Central and Eastern Europe.

| Tier | 2024 countries | All years (country-years) |
|---|---|---|
| Lower (<35%) | 14 (32%) | 497 (37%) |
| Moderate (35-45%) | 27 (61%) | 709 (52%) |
| Higher (>=45%) | 3 (7%) | 155 (11%) |

Stop rule (more than 70% in one tier in 2024): **not triggered** (61%).
Observations, not acted on:
- The 35% line sits at the peak of the distribution: 20 of 44 countries are
  between 32.5% and 37.5% in 2024, and 6 are within 1 point of 35%
  (PRT 34.2, CAN 35.0, BEL 35.2, IRL 35.5, CHE 35.8, LVA 35.9). Small
  differences move countries across it.
- The "higher" tier is thin in 2024 (CZE 45.7, SVK 47.4, ROU 50.2), and two
  of the three (Czechia, Romania) carry the largest version-gap footnotes
  (D13): their housing shares are the least certain. Czechia is 0.7 points
  above the line.

**2. Rank correlation with the housing cost overburden rate** (36 European
countries, 2003-2024, 662 country-years): weak and positive.

| Measure | pooled rho | 2024 rho (n=30) | yearly rho, median (range) |
|---|---|---|---|
| essentials_share | 0.28 | 0.30 | 0.33 (0.11 to 0.47) |
| housing_share | 0.24 | 0.14 | 0.21 (0.07 to 0.46) |
| food_share | 0.07 | 0.03 | 0.06 (-0.16 to 0.56) |

The direction is as expected, but the tiers do not track overburden
closely. Known reasons the two measures differ: the overburden rate
compares actual housing costs with disposable income and **excludes imputed
rent**; it counts people above a 40% cut-off (the tail), whereas
essentials_share is an average share of spending. So the tiers must not be
described as an affordability or overburden measure.

**3. Rank correlation with GDP per capita (PPP)** (all 49 countries,
1995-2024):

| Measure | pooled rho | 2024 rho (n=44) | yearly rho, median (range) |
|---|---|---|---|
| essentials_share | -0.43 | -0.43 | -0.61 (-0.72 to -0.38) |
| housing_share | +0.43 | +0.50 | +0.50 (+0.11 to +0.58) |
| food_share | -0.74 | -0.92 | -0.92 (-0.94 to -0.83) |

Food falls strongly with income (as expected), housing rises with it, and
the two partly cancel in essentials_share. The tiers therefore partly
reflect income level (through food), and less than food alone would.

**4. Boundary checks.**
- Type 1 (tier differs between COICOP versions): **55 of 872** overlapping
  country-years (6%), 1995-2024. Most: Bosnia (14), Germany (9, 2002-2015),
  Latvia (6), Montenegro (6), Romania (6, 2016-2022), Netherlands (4).
  Czechia 2021-2022 is among them.
- Type 2 (no observable version gap, within the margin of a threshold):
  margin as fixed in D14 = 90th percentile of the essentials version gap
  from 2020 = **2.98 points** (UK: 2.98 + 0.86 = 3.84). **217 of 417**
  country-years of the 16 countries concerned fall within it; in 2024:
  AUS 33.9, CAN 35.0, CHL 37.1, COL 36.6, GBR 36.2, ISL 36.9, JPN 43.0.
  The margin is wide because the 90th percentile is driven by the few
  countries with large gaps (median gap from 2020 is only 0.55 points).
  For context only: within 0.55 points, 36 of 417; within 1 point, 69.

### D16. Thresholds kept; post-hoc "near a boundary" margin of 1 point
*Decided after seeing D15.*

**Thresholds stay at 35% and 45%** (lower / moderate / higher).
- The pre-registered stop rule was not triggered (largest tier in 2024:
  61%, limit 70%).
- The 35% line sits on the density peak (D15), so small differences move
  countries across it. This is handled **in the presentation, not by moving
  the cut-offs**: moving them after seeing the data would fit them to the
  results, and any line placed inside a unimodal distribution has the same
  problem somewhere.

**Boundary margins**
- The **pre-registered Type 2 result stands as run** (D15): margin 2.98
  points (UK 3.84), 217 of 417 country-years flagged. It is reported, not
  replaced.
- A **second margin of +/-1 point, labelled post-hoc** (chosen after seeing
  that the pre-registered margin flagged about half of the country-years it
  was applied to). It drives the `near_tier_boundary` column and the hover
  flag, for all countries: **252 of 1,361 country-years**; in 2024 seven
  countries: BEL 35.2, CAN 35.0, CHE 35.8, IRL 35.5, LVA 35.9, PRT 34.2,
  CZE 45.7. (`NEAR_BOUNDARY_MARGIN` in `decisions.py`.)

**Type 1 headline:** **93.7% of overlapping country-years keep the same
tier across COICOP versions** (817 of 872, 1995-2024).

### D17. Outliers from the income trend (candidates for the README)
*Script: `src/find_outliers.py`*

Method: each year from 2015 to 2024, fit `share = a + b * log(GDP per capita,
PPP)` across countries; residual = actual share minus the share predicted
for the country's income level. Robustness: mean residual over 2015-2024 and
the number of years (of 10) a country is among the 5 largest deviations.
Fit: R-squared about 0.77 for food (income explains most of it) but only
about 0.31 for housing, so housing "outliers" are measured against a weak
trend.

Largest deviations in 2024 (percentage points):

| Country | Measure | Share | Residual 2024 | Mean 2015-24 | Years in top 5 | Caveat |
|---|---|---|---|---|---|---|
| Czechia | housing | 31.9 | +10.4 | +8.7 | 10 | version gap up to 6.9 pts (D13) |
| Slovakia | housing | 27.6 | +7.5 | +8.5 | 10 | none |
| Finland | housing | 29.4 | +7.0 | +6.4 | 7 | none |
| Malta | housing | 15.0 | -8.0 | -7.8 | 8 | tourism effect likely but not measured (L2) |
| Romania | food | 23.1 | +5.9 | +5.8 | 8 | none for food (housing has a version gap) |
| UK | food | 9.1 | -5.2 | -4.9 | 8 | OECD source, +0.5-0.9 pt source gap (D12) |
| Colombia | food | 22.6 | -4.0 | -6.6 | 7 | none for food |

**Excluded as GDP artefacts, not spending differences:** Luxembourg (food
+5.9, housing -8.9) and Ireland (food +5.1). Both have GDP per capita that
overstates residents' income (Luxembourg: many cross-border commuters
counted in GDP but not in the resident population; Ireland: profits of
multinational companies). Luxembourg also carries the tourism caveat.

Czechia stays a candidate despite its version gap: even subtracting the full
6.9-point gap would leave it above the income trend, but the README should
mention the caveat.

### D18. README outliers: the five chosen, and why four were left out
*Chosen from the D17 candidates.*

**Chosen** (consistently far from the income trend, 2015-2024, and any
caveat is smaller than the deviation):

| Country | Pattern | Residual 2024 / mean 2015-24 | Years in top 5 (of 10) | Caveat to mention |
|---|---|---|---|---|
| Slovakia | housing above trend | +7.5 / +8.5 | 10 | none |
| Finland | housing above trend | +7.0 / +6.4 | 7 | none |
| Czechia | housing above trend | +10.4 / +8.7 | 10 | version gap up to 6.9 pts; still above trend without it |
| Romania | food above trend | +5.9 / +5.8 | 8 | none for food |
| UK | food below trend | -5.2 / -4.9 | 8 | OECD source; 0.5-0.9 pt source gap, much smaller than the deviation |

When presenting housing outliers, say that income explains only about 31%
of cross-country differences in housing share (vs about 77% for food), so
"above the income trend" is a weaker statement for housing.

**Excluded**
- **Luxembourg** (food +5.9, housing -8.9): an artefact of GDP, not of
  spending. Its GDP per capita overstates residents' income because many
  workers commute from neighbouring countries: their output is in GDP but
  they are not in the resident population. Also carries the tourism caveat
  (L2), which lowers its shares.
- **Ireland** (food +5.1): also a GDP artefact. Profits of multinational
  companies inflate GDP per capita well above residents' income. And it is
  in the top 5 in only 2 of 10 years, so it is not consistent.
- **Malta** (housing -8.0, 8 of 10 years): consistent, but tourism very
  likely lowers its shares (a large tourism sector) and the effect could not
  be measured, because Malta is not in the OECD table used in L2. Its
  deviation may be partly or wholly that.
- **Colombia** (food -4.0; mean -6.6, 7 of 10 years): a reasonable substitute
  but not chosen. It is the only non-European, non-high-income candidate, it
  has data only from 2005, and it is outside the European focus where the
  rest of the analysis (overburden validation, tourism check) applies.

### D19. The pipeline stops on data it cannot place, instead of warning
*Added 2026-12-23. None of these cases exists in the current data; the
processed files did not change.*

- **Unknown Eurostat code** (a new country or aggregate): `load_eurostat.py`
  stops. Before, the code was only printed, and the country would have been
  missing from the map.
- **Country assigned to the OECD but absent there**: `combine_sources.py`
  stops. Otherwise it would be dropped from Eurostat and be in neither source.
- **Same observation sent twice**: `shares.py` stops. A duplicate would be
  counted twice in the essentials share.
- **Share missing in one or both COICOP versions**: not counted as a tier
  change (D15, Type 1), because a missing share has no tier.

Why stop: a printed warning is easy to miss, and the result would be a wrong
or missing country on a public map. Checked by the unit tests
(`tests/unit/test_calculations.py`).

### D20. Tooltip says "just under 35%" when rounding would cross a threshold
*Added 2026-12-23.*

Tiers use the unrounded share, but the tooltip shows one decimal. Six
country-years are just below a threshold and would round up to it: BEL 2001
(34.967), CAN 2024 (34.998), DEU 2010 (34.997), LVA 2019 (34.964), BIH 2000
(44.953) and BIH 2009 (44.997). The tooltip read "Lower (below 35%)" next to
"35.0%". It now says "just under 35%" (or 45%). Tiers and data are unchanged.
In the lists in D15 and D16, Canada's "35.0" is this 34.998: lower tier.
*Since December 2026 LVA 2019 is no longer one of them; the other five are.*

Why not more decimals: Canada would still read "35.00".

### D21. Raw files are saved exactly as received
*Added 2026-12-23.*

- Downloads were saved as text, and on Windows that changed the line endings
  of the CSV files. They are now saved byte for byte (`sources.py`). The values
  were never affected: the processed files, recomputed from the old raw files,
  are identical.
- `analyze_essentials.py` (1995-2024) and `find_outliers.py` (2015-2024) saved
  their World Bank download under one filename, so the second overwrote the
  first. The years are now part of the filename.
- Raw files downloaded before this date (October 2026) still have the changed
  line endings until the next download.

### D22. The pipeline stops when a source changes something that was reviewed
*Added 2026-12-29. On the October 2026 data every check passes and the processed
files did not change.*

Why: Eurostat's update of 18 December 2026 (first looked at in a separate copy,
loaded afterwards: D23) would have changed the map without a word:

| Change in Eurostat's data | What would have happened | Now stops |
|---|---|---|
| Albania and Norway added to the 2018 table | both switch version for their whole series (D1) | `load_eurostat.py`, `load_oecd.py`: `REVIEWED_COICOP_1999` |
| Romania revised from 2018 on, with a break in 2018 | essentials share falls from 51.0% (2017) to 39.3% (2018), which is not a real change | the same two: `REVIEWED_BREAKS` |
| New version gaps: Norway housing 6.81, Romania food 5.80 | no hover footnote (D13), because that list is written by hand | `investigate_coicop_versions.py`: `LARGE_VERSION_GAPS` must match the measured gaps |
| UK removed from both tables | its extra margin (D14) becomes empty, and the UK drops out of the Type 2 check | `analyze_essentials.py` (since then a fixed number, D23) |

A stop asks for a decision, not a quick fix: look at the change, log the
decision here, then update the list in `decisions.py`.

What was decided for each of these changes: D23.

### D23. Eurostat's December 2026 data loaded: what was decided, what changed
*Eurostat release of 18 December 2026, downloaded on 29 December. Scripts as named
in the sections above. The loaders overwrite `data/raw/`; the October raw files
are kept in `data/raw/backup_2026-10/` (not in git).*

**Decisions**

1. **Romania: only 2018 onwards is shown.** Eurostat revised 2018-2024 (total
   spending 1-3% lower, food and housing much lower) and marks 2018 as a break,
   but did not revise the years before. The essentials share would fall from
   51.0% (2017) to 39.3% (2018). 2010-2017 keep their published amounts but have
   no share (`not_comparable = True`, `NOT_COMPARABLE` in `decisions.py`).
   - Why not the 1999 version: it ends in 2022, and its 2022 shares are the same
     as its 2020 shares (food 24.95%, housing 18.39%), so they look estimated.
   - If Eurostat revises the earlier years later, they can come back.
2. **Norway and Albania: switched to COICOP 2018**, following D1.
   - Norway changes a lot: housing in 2022 is 29.7% instead of 22.9%, mostly
     because imputed rent is valued higher (in 2021, 19.9% of spending instead
     of 13.1%). The new series has no jump. Norway
     moves from lower to moderate in 14 years and gets a footnote (gap 6.81).
   - Albania changes by about 1 point in every year; 2005 and 2006 move from
     higher to moderate.
3. **2025 stays out of the map.** 33 of 38 European countries have it now, but
   outside Europe only Canada (OECD data of October): most of the world map would
   be empty.
4. **The OECD data is still that of 6 October**, because the OECD's download
   service refused requests (error 403) on 29 December. `oecd_shares.csv` was
   recomputed from the saved raw files; no value changed. The comparison in D11
   was not repeated, because the two sources are now from different dates.
5. **The UK's extra margin is fixed at 0.86 points** (`UK_SOURCE_GAP`), the value
   measured in October: Eurostat removed the UK, so it cannot be measured again.
6. **Breaks in series:** Italy 2010 is marked as a break too, but the share does
   not jump (37.1% in 2009, 36.8% in 2010). Shown, with the flag in the hover.

**Results, October and now**

| | October 2026 | December 2026 |
|---|---|---|
| 2024 tiers: lower / moderate / higher | 14 / 27 / 3 | 14 / 28 / 2 (CZE 45.7, SVK 47.2) |
| 2024 median; stop rule (limit 70% in one tier) | 36.8%; 61% | 36.8%; 64%, not triggered |
| Romania 2024 | 50.2% | 39.4% |
| Other 2024 shares | | all within 1.1 points, no tier change |
| Country-years shown | 1,361 | 1,353 (Romania 2010-2017 removed) |
| Same tier in both COICOP versions (D15, Type 1) | 93.7% (817 of 872) | 93.0% (860 of 925) |
| Type 2 margin; country-years within it | 2.98; 217 of 417 | 3.27; 184 of 358 |
| Within 1 point of a line (D16) | 252; 7 countries in 2024 | 242; the same 7 countries |
| Rank correlation with GDP, 2024: food / housing / essentials | -0.92 / +0.50 / -0.43 | -0.93 / +0.54 / -0.42 |
| Rank correlation with overburden, 2024 (essentials) | 0.30 | 0.28 |
| Version gap from 2020, median: food / housing (D2) | 0.24 / 0.33 | 0.28 / 0.53 |
| Income trend, median R-squared: food / housing (D17) | 0.77 / 0.31 | 0.79 / 0.37 |
| Imputed-rent share and home ownership, 2022: correlation (L1) | 0.13 | 0.19 |

**README outliers (D18):** Romania is taken out: its food share is no longer far
from the income trend (18.6% in 2024). The other four stay: Slovakia (mean +8.6
points), Finland (+6.4) and Czechia (+8.7) for housing, the UK (-4.7) for food.

The thresholds are unchanged.

### D24. Türkiye added to the tourism note
*Corrected 2026-12-30. Script: `src/investigate_tourism.py`. No new download:
recomputed from the saved raw files.*

The script dropped every country without figures for tourists' spending (P34) and
residents' spending abroad (P33). The OECD table has neither for Türkiye, but it
does have the two totals (P31DC and P31NC), and the multiplier needs only those. So
Türkiye was left out without a message, although its shares are lowered by more
than 5%.

- Multiplier 1.111: a 25% housing share would be 27.8%, the second largest effect
  after Croatia. No other country was wrongly left out.
- Changed: the hover note and `high_tourism` for Türkiye, in every year. No share,
  tier or correlation changed.
- Without P33 and P34 the difference between Türkiye's two totals cannot be
  checked against its parts, as it can for the other six.

## Missing values (both sources, 1995-2024)
*Script: `src/check_missing_values.py`*

49 countries x 30 years = 1,470 country-years; **117 missing (8.0%)**:
94 not published, 15 frozen back-data and 8 not comparable (both Romania). (UK from the OECD, D12.)

- **No gaps inside any country's series.** All missing years are at the start
  or the end.
- **Late starters:** BA, MK 2000; COL 2005; ME 2006; XK 2008; TR 2009;
  CHL 2018; RO 2018 (D3, D23).
- **Early enders:** XK 2017, CRI 2021, LT, MK, NO 2023.
- **2024 (the map's default year): 44 of 49 countries.** Missing: LT, MK,
  NO, XK, CRI.
- **No imputed-rent figure for the hover:** CH, TR (confidential), KOR, NZL,
  COL, CHL (not published).

## Limitations (open issues, not fixed)

### L1. Imputed rent is not estimated consistently across countries
*Script: `src/investigate_imputed_rent.py` (COICOP 2018, 2022)*

- Imputed rent is 22% of housing & utilities in Poland but 72% in Hungary,
  and its share barely relates to how many people own their home
  (correlation 0.19).
- Implied imputed rent per owner vs. actual rent per tenant ranges from
  0.29 (Malta) and 0.41 (Poland) to 4.59 (Slovenia), median 1.20. Some spread
  is expected (owners' homes are often larger; "tenants" includes people
  paying reduced or no rent), but this range points to different estimation
  methods rather than different housing costs.
- Without imputed rent the housing ranking would change a lot: Poland 20th
  -> 3rd, Germany 11th -> 2nd, Hungary 18th -> 30th (among the ~30 European
  countries with data).

### L2. Totals include tourists' spending (domestic concept)
*Script: `src/investigate_tourism.py` (OECD table 5 "on the territory and abroad", 2022)*

The total counts all household spending on a country's territory, including
by foreign visitors, and excludes residents' spending abroad. Tourist spending
inflates the total, which pushes shares down. Within 5% for most countries;
on a residents-only total a 25% housing share would be: Croatia 32.4%,
Türkiye 27.8% (D24), Greece 27.7%, Portugal 27.6%, Luxembourg 27.3%, Iceland
26.5%, Spain 26.4%.
An upper bound for food (tourists do buy food). Malta and Cyprus are probably
affected but not in the OECD table. 2022 only.

### L4. Kosovo cannot be shown on the map
Plotly's built-in world maps (110m and 50m resolution) have no Kosovo shape
with a country code (`XKX` or any other). Checked by rendering: Serbia's
shape on the map **includes Kosovo's territory** (Serbia's fill reaches the
Albanian and North Macedonian borders). So on the map, Kosovo's area shows
**Serbia's colour and hover**, not Kosovo's own figures. Kosovo's data
(2008-2017) stays in `shares.csv`; the page says so in its notes. Fixing this
would need a custom base map (GeoJSON with a Kosovo shape); decided against
(documented limitation instead).

Safeguards (`src/build_map.py`):
- Kosovo rows are never sent to the map (`NOT_MAPPABLE`), so they cannot
  change any colour or hover.
- `check_kosovo_isolated()` runs on every build and stops it unless, in all
  30 years, `XKX` is absent from every frame and Serbia appears exactly once
  with its own tier and its own hover.
- Serbia's hover says that its shape also covers Kosovo and that Kosovo's
  figures are not shown.
- Side effect found by the colour check: with Kosovo removed, 2018-2021 have
  no "No data" country. Every frame now carries all four tiers (an empty one
  where needed), otherwise the previous year's grey countries would have
  stayed on screen. The legend entries are separate, permanent traces, so
  "No data" stays in the legend in those years too.

### L3. Provisional and revised data
Recent years are often provisional (D6), and the version comparison (D2) shows
that revisions can move shares by several points.

### L5. Bulgaria's 2006 food figure looks like an error in the source
Food spending falls from 3,694 to 3,394 million in 2006 and then rises to 4,979
million in 2007, while total spending grows every year (17,342, 19,139, 23,431
million). The food share goes 21.3% -> 17.7% -> 21.3%. Both COICOP versions show
it, and so does Eurostat's December 2026 update. **The cause is not verified.**

Shown as published. The tier does not change (essentials share 38.2%, 35.4%,
37.5%: moderate in all three years), but 2006 gets the "near a tier boundary"
flag because of it.
