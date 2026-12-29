"""Unit tests for the calculations: tiers, shares, version choice, hover text.

Small made-up inputs with answers that can be checked by hand. No downloads.

Run from the project root:
    uv run pytest
"""

import html

import pandas as pd
import pytest

import sources
from analyze_essentials import uk_source_gap
from build_map import MAP_DEFAULT_YEAR, country_year_table, share_text, tier_index, values_table
from combine_sources import combine
from decisions import LARGE_VERSION_GAPS
from investigate_coicop_versions import check_footnotes
from load_eurostat import check_country_codes, choose_versions
from shares import check_breaks, check_version_choice, compute_shares
from tier_checks import assign_tier, find_tier_disagreements


def raw_rows(country, year, amounts, version="2018"):
    """Raw observations for one country-year, in the loaders' long format."""
    rows = []
    for coicop, value in amounts.items():
        rows.append(
            {
                "country_code": country,
                "year": year,
                "unit": "CP_MNAC",
                "coicop": coicop,
                "value": value,
                "flag": None,
                "coicop_version": version,
            }
        )
    return rows


def share_row(result, year, coicop):
    """The single result row for one year and category."""
    rows = result[(result["year"] == year) & (result["coicop"] == coicop)]
    assert len(rows) == 1
    return rows.iloc[0]


# --- tiers ----------------------------------------------------------------------

@pytest.mark.parametrize(
    "share, tier",
    [(34.999, 0), (35, 1), (44.999, 1), (45, 2)],
)
def test_share_on_a_threshold_moves_up_a_tier(share, tier):
    assert assign_tier(share, [35, 45]) == tier


def test_missing_share_has_no_tier():
    assert assign_tier(float("nan"), [35, 45]) is None


def test_missing_shares_are_not_a_tier_change():
    """Only country-years with a share in BOTH versions can disagree."""
    missing = float("nan")
    overlap = pd.DataFrame(
        {
            "geo": ["same", "changed", "both missing", "one missing"],
            "year": [2020, 2020, 2020, 2020],
            "essentials_share_1999": [36, 34, missing, missing],
            "essentials_share_2018": [37, 36, missing, 36],
        }
    )
    result = find_tier_disagreements(overlap, "essentials", [35, 45])
    assert result["geo"].tolist() == ["changed"]


# --- shares ---------------------------------------------------------------------

def test_shares_are_percentages_of_the_total():
    amounts = {"TOTAL": 200, "CP01": 30, "CP04": 50, "CP042": 20}
    result = compute_shares(pd.DataFrame(raw_rows("DE", 2020, amounts)), "Eurostat", {"DE": "DEU"})

    food = share_row(result, 2020, "CP01")
    housing = share_row(result, 2020, "CP04")
    assert food["share_pct"] == pytest.approx(15)
    assert housing["share_pct"] == pytest.approx(25)
    assert housing["imputed_rent_share_pct"] == pytest.approx(10)
    # The essentials share belongs to the country-year, so both rows carry it.
    assert food["essentials_share"] == pytest.approx(40)
    assert housing["essentials_share"] == pytest.approx(40)


def test_missing_category_gives_no_essentials_share():
    """Food alone must not pass as food + housing."""
    amounts = {"TOTAL": 200, "CP01": 30}  # housing not published
    result = compute_shares(pd.DataFrame(raw_rows("DE", 2020, amounts)), "Eurostat", {"DE": "DEU"})

    food = share_row(result, 2020, "CP01")
    housing = share_row(result, 2020, "CP04")
    assert food["share_pct"] == pytest.approx(15)
    assert pd.isna(housing["share_pct"])
    assert pd.isna(food["essentials_share"])
    assert pd.isna(housing["essentials_share"])


def test_romania_frozen_years_have_amounts_but_no_share():
    """2009 is the last frozen year, 2010 the first real one (DATA_NOTES D3)."""
    amounts = {"TOTAL": 200, "CP01": 30, "CP04": 50, "CP042": 20}
    rows = raw_rows("RO", 2009, amounts) + raw_rows("RO", 2010, amounts)
    result = compute_shares(pd.DataFrame(rows), "Eurostat", {"RO": "ROU"})

    frozen = share_row(result, 2009, "CP04")
    assert frozen["frozen_back_data"]
    assert frozen["spending_mnac"] == 50  # the published value is kept
    assert pd.isna(frozen["share_pct"])
    assert pd.isna(frozen["imputed_rent_share_pct"])
    assert pd.isna(frozen["essentials_share"])

    measured = share_row(result, 2010, "CP04")
    assert not measured["frozen_back_data"]
    assert measured["essentials_share"] == pytest.approx(40)


@pytest.mark.parametrize("repeated", ["TOTAL", "CP01", "CP04", "CP042"])
def test_duplicate_observations_stop_the_calculation(repeated):
    """A value sent twice would otherwise be counted twice."""
    amounts = {"TOTAL": 200, "CP01": 30, "CP04": 50, "CP042": 20}
    rows = raw_rows("DE", 2020, amounts) + raw_rows("DE", 2020, {repeated: amounts[repeated]})
    with pytest.raises(pd.errors.MergeError):
        compute_shares(pd.DataFrame(rows), "Eurostat", {"DE": "DEU"})


# --- country codes and sources ----------------------------------------------------

def test_unknown_country_code_stops_the_loader():
    data = pd.DataFrame(raw_rows("DE", 2022, {"TOTAL": 100}) + raw_rows("ZZ", 2022, {"TOTAL": 100}))
    with pytest.raises(ValueError, match="ZZ"):
        check_country_codes(data)


def test_known_country_codes_pass():
    check_country_codes(pd.DataFrame(raw_rows("EL", 2022, {"TOTAL": 100})))


def processed_rows(source, countries):
    """The columns combine() needs, one row per country."""
    return pd.DataFrame({"source": source, "iso3": countries, "year": 2022, "coicop": "CP01"})


def test_uk_comes_from_the_oecd_only():
    combined = combine(processed_rows("Eurostat", ["DEU", "GBR"]), processed_rows("OECD", ["GBR", "USA"]))
    assert dict(zip(combined["iso3"], combined["source"])) == {"DEU": "Eurostat", "GBR": "OECD", "USA": "OECD"}


def test_country_moved_to_the_oecd_must_be_in_the_oecd_data():
    """Otherwise it would be dropped from Eurostat and be in neither source."""
    with pytest.raises(ValueError, match="GBR"):
        combine(processed_rows("Eurostat", ["DEU", "GBR"]), processed_rows("OECD", ["USA"]))


def test_country_in_both_sources_stops_the_script():
    with pytest.raises(ValueError, match="DEU"):
        combine(processed_rows("Eurostat", ["DEU"]), processed_rows("OECD", ["DEU", "GBR"]))


# --- COICOP version choice --------------------------------------------------------

def test_version_choice():
    """2018 if available, otherwise 1999; Lithuania is the exception (D1)."""
    raw_2018 = pd.DataFrame(
        raw_rows("DE", 2022, {"TOTAL": 100}) + raw_rows("LT", 2022, {"TOTAL": 100})
    )
    raw_1999 = pd.DataFrame(
        raw_rows("DE", 2022, {"TOTAL": 100}, "1999")
        + raw_rows("LT", 2022, {"TOTAL": 100}, "1999")
        + raw_rows("NO", 2022, {"TOTAL": 100}, "1999")
    )
    assert choose_versions(raw_2018, raw_1999) == {"DE": "2018", "LT": "1999", "NO": "1999"}


def test_reviewed_versions_pass():
    check_version_choice({"DE": "2018", "LT": "1999", "NO": "1999"}, "Eurostat")
    check_version_choice({"JPN": "2018", "USA": "1999"}, "OECD")


@pytest.mark.parametrize("source, country", [("Eurostat", "NO"), ("OECD", "USA")])
def test_country_switching_version_stops_the_loader(source, country):
    """Eurostat added Norway to its 2018 table in December 2026 (D22)."""
    with pytest.raises(ValueError, match=f"{country} from 1999 to 2018"):
        check_version_choice({country: "2018"}, source)


# --- changes in the source data (D22) ---------------------------------------------

def test_only_new_breaks_in_series_stop_the_loader():
    rows = raw_rows("AT", 2022, {"TOTAL": 200, "CP01": 30})   # reviewed
    for row in rows:
        row["flag"] = "b"
    check_breaks(pd.DataFrame(rows))

    romania = raw_rows("RO", 2018, {"TOTAL": 200, "CP01": 30})
    romania[0]["flag"] = "b"   # on the total only
    romania[1]["flag"] = "p"
    with pytest.raises(ValueError, match="RO 2018"):
        check_breaks(pd.DataFrame(rows + romania))


def version_gaps(extra_rows=()):
    """The gaps behind the current footnotes, one row each, plus `extra_rows`."""
    codes = {"LVA": "LV", "ROU": "RO", "CZE": "CZ", "MNE": "ME", "BIH": "BA"}
    rows = []
    for (iso3, code), gap in LARGE_VERSION_GAPS.items():
        food, housing = (gap, 0) if code == "CP01" else (0, gap)
        rows.append({"geo": codes[iso3], "food_gap": food, "housing_gap": -housing})
    return pd.DataFrame(rows + list(extra_rows))


def test_footnotes_match_the_measured_gaps():
    check_footnotes(version_gaps([{"geo": "DE", "food_gap": 1.0, "housing_gap": 3.9}]))


def test_large_gap_without_a_footnote_stops_the_script():
    with pytest.raises(ValueError, match="NOR CP04: measured 6.81, footnote none"):
        check_footnotes(version_gaps([{"geo": "NO", "food_gap": 1.8, "housing_gap": 6.81}]))


def uk_shares(years, share):
    return pd.DataFrame({"iso3": "GBR", "coicop": "CP01", "year": years, "essentials_share": share})


def test_uk_source_gap_needs_a_common_year():
    assert uk_source_gap(uk_shares([2018, 2019], 36.0), uk_shares([2019, 2020], 36.5)) == pytest.approx(0.5)
    with pytest.raises(ValueError, match="UK"):
        uk_source_gap(uk_shares([], 36.0), uk_shares([2019, 2020], 36.5))


# --- hover text -------------------------------------------------------------------

@pytest.mark.parametrize(
    "share, text",
    [
        (34.94, "34.9%"),
        (34.998, "just under 35%"),  # Canada 2024
        (35.0, "35.0%"),
        (44.997, "just under 45%"),  # Bosnia and Herzegovina 2009
        (45.02, "45.0%"),
    ],
)
def test_share_text(share, text):
    assert share_text(share) == text


def test_share_text_never_contradicts_the_tier():
    """Every share from 30.000 to 50.000: a printed number has the share's own tier."""
    for thousandths in range(30_000, 50_001):
        share = thousandths / 1000
        text = share_text(share)
        if text.startswith("just under"):
            assert share < float(text.removeprefix("just under ").rstrip("%"))
        else:
            assert tier_index(float(text.rstrip("%"))) == tier_index(share), f"{share} -> {text}"


# --- raw downloads ----------------------------------------------------------------

class FakeResponse:
    """Stands in for requests' response, so the tests need no internet."""

    def __init__(self, content):
        self.content = content
        self.text = content.decode("utf-8")

    def raise_for_status(self):
        pass


def test_raw_download_is_saved_byte_for_byte(monkeypatch, tmp_path):
    sent = "geo,value\r\nTürkiye,1\r\n".encode("utf-8")
    monkeypatch.setattr(sources, "RAW_DIR", tmp_path)
    monkeypatch.setattr(sources.requests, "get", lambda url, timeout: FakeResponse(sent))

    data = sources.download_eurostat("dataset", "key", "raw.csv")
    assert (tmp_path / "raw.csv").read_bytes() == sent
    assert data["geo"].tolist() == ["Türkiye"]


def test_worldbank_downloads_do_not_overwrite_each_other(monkeypatch, tmp_path):
    sent = b'[{"pages": 1}, [{"countryiso3code": "DEU", "date": "2020", "value": 1.5}]]'
    monkeypatch.setattr(sources, "RAW_DIR", tmp_path)
    monkeypatch.setattr(sources.requests, "get", lambda url, timeout: FakeResponse(sent))

    sources.download_worldbank("GDP", "gdp", 1995, 2024)
    data = sources.download_worldbank("GDP", "gdp", 2015, 2024)
    assert sorted(path.name for path in tmp_path.iterdir()) == ["gdp_1995_2024.json", "gdp_2015_2024.json"]
    assert data.to_dict("records") == [{"iso3": "DEU", "year": 2020, "value": 1.5}]


# --- the table under the map -------------------------------------------------------

def test_table_shows_the_same_values_as_the_hover():
    table = country_year_table()
    in_year = table[table["year"] == MAP_DEFAULT_YEAR]
    page_table = html.unescape(values_table(table))
    assert page_table.count('<th scope="row">') == len(in_year)
    for _, country in in_year.iterrows():
        essentials, tier, food, housing, imputed, source = country["cells"]
        assert "<td>" + "</td><td>".join(country["cells"]) + "</td>" in page_table
        if essentials == "No data":
            assert "No data" in country["hover"]
        else:
            assert f"Essentials {essentials} (food {food}, housing {housing})" in country["hover"]
            assert f"imputed rent {imputed}" in country["hover"]
            assert tier in country["hover"] and source in country["hover"]
        for note in country["notes"]:
            assert note in country["hover"] and note in page_table
