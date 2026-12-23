"""Combine the Eurostat and OECD shares into one file for the map.

Every country comes from exactly one source (sources are never mixed within
a country). By default that is Eurostat; decisions.SOURCE_OVERRIDES moves a
country's whole series to the OECD (the UK). eurostat_shares.csv still
contains those countries, so the two sources can be compared; they are
dropped here. The script stops with an error if a country ends up in both, or
if a country moved to the OECD is not in the OECD data.

Run from the project root, after src/load_eurostat.py and src/load_oecd.py:
    uv run python src/combine_sources.py
"""

import pandas as pd

from decisions import SOURCE_OVERRIDES
from sources import PROCESSED_DIR


def combine(eurostat, oecd):
    """One table with every country from exactly one source."""
    moved = []
    for iso3, source in SOURCE_OVERRIDES.items():
        if source == "OECD":
            moved.append(iso3)
    # Dropping a country from Eurostat is only safe if the OECD has it.
    not_in_oecd = sorted(set(moved) - set(oecd["iso3"]))
    if not_in_oecd:
        raise ValueError(f"Assigned to the OECD but not in the OECD data: {not_in_oecd}")
    eurostat = eurostat[~eurostat["iso3"].isin(moved)]
    print(f"Taken from the OECD instead of Eurostat: {', '.join(moved)}")

    in_both = set(eurostat["iso3"]) & set(oecd["iso3"])
    if in_both:
        raise ValueError(f"Countries in both sources: {sorted(in_both)}")

    combined = pd.concat([eurostat, oecd], ignore_index=True)
    return combined.sort_values(["iso3", "year", "coicop"])


def main():
    eurostat = pd.read_csv(PROCESSED_DIR / "eurostat_shares.csv")
    oecd = pd.read_csv(PROCESSED_DIR / "oecd_shares.csv")
    combined = combine(eurostat, oecd)

    path = PROCESSED_DIR / "shares.csv"
    combined.to_csv(path, index=False)

    countries = combined.groupby("source")["iso3"].nunique()
    print(f"Saved {len(combined)} rows to {path}")
    print(countries.to_string())


if __name__ == "__main__":
    main()
