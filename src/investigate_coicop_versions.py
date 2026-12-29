"""Compare Eurostat's two versions of household consumption by purpose.

- nama_10_co3_p3: COICOP 1999 classification (older)
- nama_10_cp18:   COICOP 2018 classification (newer)

Questions:
1. Which countries and years does each version cover?
2. Where both have data, how different are the food and housing shares?
3. Are there suspicious series, e.g. shares that stay exactly the same for
   many years (a sign of estimated back-data rather than measured data)?

Run from the project root:
    uv run python src/investigate_coicop_versions.py
"""

import pandas as pd

from country_codes import EUROSTAT_AGGREGATES, EUROSTAT_TO_ISO3
from decisions import FROZEN_BACK_DATA, LARGE_VERSION_GAPS, NOT_COMPARABLE, in_period
from sources import download_eurostat, save_check

LARGE_GAP = 4  # percentage points; gaps this big are listed one by one


def compute_shares(raw, coicop_column):
    """Food and housing shares per country and year, from one dataset."""
    df = raw[raw["unit"] == "CP_MNAC"]
    df = df[~df["geo"].isin(EUROSTAT_AGGREGATES)]

    # One row per country-year, one column per COICOP item.
    wide = df.pivot_table(
        index=["geo", "TIME_PERIOD"], columns=coicop_column, values="OBS_VALUE"
    )
    wide = wide.reset_index()

    result = pd.DataFrame()
    result["geo"] = wide["geo"]
    result["year"] = wide["TIME_PERIOD"]
    result["food_share"] = wide["CP01"] / wide["TOTAL"] * 100
    result["housing_share"] = wide["CP04"] / wide["TOTAL"] * 100
    # A country-year only counts as covered if both shares can be computed.
    result = result.dropna(subset=["food_share", "housing_share"])
    return result


def coverage(shares):
    """First year, last year and number of years per country."""
    grouped = shares.groupby("geo")["year"]
    table = pd.DataFrame(
        {
            "first_year": grouped.min(),
            "last_year": grouped.max(),
            "n_years": grouped.count(),
        }
    )
    return table


def gap_stats_by_period(both):
    """Typical and worst-case gap between versions, per period.

    Periods: all years, before 2015, 2015 onwards, and 2020 onwards (a subset
    of 2015 onwards, reported separately because recent years are what the
    map will mostly be looked at for).
    """
    periods = {
        "all years": both,
        "before 2015": both[both["year"] < 2015],
        "2015 onwards": both[both["year"] >= 2015],
        "2020 onwards": both[both["year"] >= 2020],
    }
    rows = []
    for period, data in periods.items():
        for measure in ["food", "housing"]:
            size = data[f"{measure}_gap"].abs()
            worst_row = data.loc[size.idxmax()]
            rows.append(
                {
                    "period": period,
                    "measure": measure,
                    "country_years": len(size),
                    "median": round(size.median(), 2),
                    "p90": round(size.quantile(0.9), 2),
                    "max": round(size.max(), 2),
                    "max_at": f"{worst_row['geo']} {worst_row['year']}",
                }
            )
    return pd.DataFrame(rows)


def check_footnotes(both):
    """Stop if the hover footnotes no longer match the measured gaps.

    LARGE_VERSION_GAPS in decisions.py is written by hand, so after new data a
    country could have a large gap and no footnote, or an outdated number.
    """
    measured = {}
    for geo, group in both.groupby("geo"):
        for measure, code in [("food", "CP01"), ("housing", "CP04")]:
            largest = group[f"{measure}_gap"].abs().max()
            if largest >= LARGE_GAP:
                measured[(EUROSTAT_TO_ISO3[geo], code)] = round(float(largest), 2)

    problems = []
    for key in sorted(set(measured) | set(LARGE_VERSION_GAPS)):
        if measured.get(key) != LARGE_VERSION_GAPS.get(key):
            problems.append(
                f"{key[0]} {key[1]}: measured {measured.get(key, f'under {LARGE_GAP}')}, "
                f"footnote {LARGE_VERSION_GAPS.get(key, 'none')}"
            )
    if problems:
        raise ValueError(
            f"LARGE_VERSION_GAPS in decisions.py does not match the data: {'; '.join(problems)}"
        )
    print("\nFootnote check: LARGE_VERSION_GAPS matches the measured gaps.")


def find_frozen_shares(shares, label):
    """Report countries where both shares repeat exactly from year to year.

    Real spending patterns always move a little. Identical shares (to two
    decimals) for several years in a row suggest the back-data was estimated
    by holding the spending structure fixed.
    """
    for geo, group in shares.groupby("geo"):
        group = group.sort_values("year")
        food = group["food_share"].round(2)
        housing = group["housing_share"].round(2)
        unchanged = (food.diff() == 0) & (housing.diff() == 0)
        if unchanged.sum() >= 2:
            years = group.loc[unchanged, "year"]
            first = years.min() - 1  # the year before the first repeat
            print(
                f"  {label}: {geo} has identical shares in "
                f"{unchanged.sum() + 1} consecutive years ({first}-{years.max()})"
            )


def main():
    raw_99 = download_eurostat(
        "nama_10_co3_p3", "A.CP_MNAC.TOTAL+CP01+CP04.", "nama_10_co3_p3_all.csv"
    )
    raw_18 = download_eurostat(
        "nama_10_cp18", "A.CP_MNAC.TOTAL+CP01+CP04.", "nama_10_cp18_all.csv"
    )

    shares_99 = compute_shares(raw_99, "coicop")
    shares_18 = compute_shares(raw_18, "coicop18")

    # 1. Coverage side by side.
    cov = coverage(shares_99).join(
        coverage(shares_18), how="outer", lsuffix="_1999", rsuffix="_2018"
    )
    cov = cov.reset_index()
    print("\nCoverage (country-years with both shares):")
    print(cov.to_string(index=False))
    save_check(cov, "coicop_versions_coverage.csv")

    # 2. Differences where both versions have the same country and year.
    both = shares_99.merge(shares_18, on=["geo", "year"], suffixes=("_1999", "_2018"))
    both["food_gap"] = both["food_share_2018"] - both["food_share_1999"]
    both["housing_gap"] = both["housing_share_2018"] - both["housing_share_1999"]

    # Leave out the years that are not on the map (Romania before 2018): their
    # 2018 values are frozen or not revised, so the gap says nothing about the
    # figures that are shown.
    hidden = []
    for geo, year in zip(both["geo"], both["year"]):
        hidden.append(in_period(FROZEN_BACK_DATA, geo, year) or in_period(NOT_COMPARABLE, geo, year))
    both["hidden"] = hidden
    print(f"\nExcluding {sum(hidden)} country-years that are not shown from the gap statistics.")
    both = both[~both["hidden"]].drop(columns="hidden")
    save_check(both, "coicop_versions_overlap.csv")

    margin = gap_stats_by_period(both)
    print("\nGap between versions by period (percentage points, absolute):")
    print(margin.to_string(index=False))
    save_check(margin, "coicop_versions_gap_by_period.csv")

    # Worst cases: candidates for a footnote in the hover.
    print(f"\nCountry-years with a gap of {LARGE_GAP}+ points (either measure):")
    large = both[
        (both["food_gap"].abs() >= LARGE_GAP) | (both["housing_gap"].abs() >= LARGE_GAP)
    ]
    large = large[["geo", "year", "food_gap", "housing_gap"]]
    print(large.round(2).to_string(index=False))
    save_check(large, "coicop_versions_large_gaps.csv")

    print("\nLargest absolute gap per country (percentage points):")
    per_country = both.groupby("geo")[["food_gap", "housing_gap"]].agg(
        lambda gaps: gaps.abs().max()
    )
    per_country = per_country.sort_values("housing_gap", ascending=False)
    print(per_country.round(2).to_string())

    # 3. Frozen shares.
    print("\nSeries with frozen shares:")
    find_frozen_shares(shares_99, "COICOP 1999")
    find_frozen_shares(shares_18, "COICOP 2018")

    # Series breaks are flagged "b" by Eurostat.
    for label, raw in [("COICOP 1999", raw_99), ("COICOP 2018", raw_18)]:
        breaks = raw[raw["OBS_FLAG"] == "b"]
        breaks = breaks[["geo", "TIME_PERIOD"]].drop_duplicates()
        print(f"\nBreaks in series ({label}):")
        if len(breaks) == 0:
            print("  none")
        else:
            print(breaks.to_string(index=False))

    # Last, so that the tables above are printed and saved either way.
    check_footnotes(both)


if __name__ == "__main__":
    main()
