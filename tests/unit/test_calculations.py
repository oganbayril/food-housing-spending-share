"""Unit tests for the calculations: tiers, shares, version choice, hover text.

Small made-up inputs with answers that can be checked by hand. No downloads.

Run from the project root:
    uv run pytest
"""

import pandas as pd
import pytest

import sources
from build_map import share_text, tier_index
from load_eurostat import choose_versions
from shares import compute_shares
from tier_checks import assign_tier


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
