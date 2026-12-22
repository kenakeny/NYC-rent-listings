import numpy as np
import pandas as pd
import pytest

from app import analytics, config, data_loader


def _searchable(frame: pd.DataFrame) -> pd.DataFrame:
    frame["search_text"] = (
        frame["title"] + " " + frame["neighbourhood"] + " " + frame["borough"]
    ).str.lower()
    return frame


@pytest.fixture
def airbnb():
    return _searchable(pd.DataFrame({
        "title": ["Sunny loft", "Cozy room", "Park view", "quiet studio"],
        "borough": ["Manhattan", "Manhattan", "Brooklyn", "Queens"],
        "neighbourhood": ["Harlem", "Chelsea", "Bushwick", "Astoria"],
        "room_type": ["Entire home/apt", "Private room", "Private room", "Entire home/apt"],
        "year": pd.array([2003, 2012, 2021, 2021], dtype="Int64"),
        "price": [200.0, 100.0, 80.0, 120.0],
    }))


@pytest.fixture
def craigslist():
    return _searchable(pd.DataFrame({
        "title": ["Big 2BR", "Placeholder price", "Room (no fee)"],
        "borough": ["Manhattan", "Manhattan", "Brooklyn"],
        "neighbourhood": ["Harlem", "Chelsea", "Bushwick"],
        "room_type": ["Entire home/apt", "Private room", "Private room"],
        "price": [3000.0, np.nan, 1600.0],
    }))


def _by_key(kpis):
    return {kpi["key"]: kpi for kpi in kpis}


def _series(result):
    return {line["name"]: line["data"] for line in result["series"]}


def test_compare_directions_and_missing_values():
    assert analytics.compare(110, 100) == (10.0, "up")
    assert analytics.compare(90, 100) == (-10.0, "down")
    assert analytics.compare(100, 100) == (0.0, "flat")
    assert analytics.compare(None, 100) == (None, "flat")
    assert analytics.compare(5, 0) == (None, "flat")


def test_format_value():
    assert analytics.format_value(2300.4, "currency") == "$2,300"
    assert analytics.format_value(20.909, "decimal") == "20.9"
    assert analytics.format_value(102058, "integer") == "102,058"
    assert analytics.format_value(None, "currency") == analytics.MISSING
    assert analytics.format_value(float("nan"), "decimal") == analytics.MISSING


def test_citywide_kpis(airbnb, craigslist):
    kpis = _by_key(analytics.build_kpis(airbnb, craigslist))

    assert list(kpis) == ["total_listings", "median_nightly", "median_rent", "breakeven_nights"]
    assert kpis["total_listings"]["value"] == 7
    assert kpis["median_nightly"]["value"] == 110
    assert kpis["median_rent"]["value"] == 2300
    assert kpis["breakeven_nights"]["value"] == pytest.approx(2300 / 110)
    assert {kpi["delta_pct"] for kpi in kpis.values()} == {0.0}


def test_borough_kpis_compare_with_citywide(airbnb, craigslist):
    kpis = _by_key(analytics.build_kpis(airbnb, craigslist, borough="Manhattan"))

    # Count compares with the average borough (7 / 5), medians with the whole city.
    assert kpis["total_listings"]["value"] == 4
    assert kpis["total_listings"]["delta_pct"] == 185.7
    assert kpis["median_nightly"]["delta_pct"] == 36.4
    assert kpis["median_rent"]["delta_pct"] == 30.4
    assert kpis["breakeven_nights"]["value"] == 20
    assert kpis["breakeven_nights"]["delta_direction"] == "down"


@pytest.mark.parametrize("dataset, total", [("combined", 7), ("airbnb", 4), ("craigslist", 3)])
def test_total_listings_follows_dataset(airbnb, craigslist, dataset, total):
    kpis = _by_key(analytics.build_kpis(airbnb, craigslist, dataset))
    assert kpis["total_listings"]["value"] == total


def test_empty_selection_has_no_medians(airbnb, craigslist):
    kpis = _by_key(analytics.build_kpis(airbnb, craigslist, borough="Bronx"))

    assert kpis["total_listings"]["value"] == 0
    for key in ("median_nightly", "median_rent", "breakeven_nights"):
        assert kpis[key]["value"] is None
        assert kpis[key]["formatted"] == analytics.MISSING
        assert kpis[key]["delta_pct"] is None


@pytest.mark.parametrize("range_key, first_year", [("10Y", 2012), ("25Y", 2003), ("All", 2003)])
def test_year_window_is_anchored_at_newest_year(airbnb, range_key, first_year):
    years = analytics.year_window(airbnb, range_key)
    assert (years[0], years[-1]) == (first_year, 2021)


def test_trend_series_adds_borough_comparison(airbnb, craigslist):
    result = analytics.build_series(
        airbnb, craigslist, "airbnb", range_key="10Y", borough="Manhattan"
    )

    assert result["labels"] == [str(year) for year in range(2012, 2022)]
    assert list(_series(result)) == ["Manhattan", "Citywide"]
    assert _series(result)["Citywide"][0] == 100
    assert _series(result)["Citywide"][-1] == 100  # median of 80 and 120
    assert _series(result)["Manhattan"][-1] is None


def test_craigslist_series_falls_back_to_boroughs(airbnb, craigslist):
    result = analytics.build_series(airbnb, craigslist, "craigslist", view="trend")

    assert result["view"] == "boroughs"
    assert not result["trend_supported"] and not result["range_supported"]
    assert result["labels"] == list(config.BOROUGHS)
    assert result["series"][0]["data"] == [3000, 1600, None, None, None]


def test_combined_borough_series_is_breakeven(airbnb, craigslist):
    result = analytics.build_series(airbnb, craigslist, "combined", view="boroughs")

    assert result["unit"] == "decimal"
    assert result["series"][0]["data"] == [20, 20, None, None, None]


def test_range_filters_airbnb_borough_view(airbnb, craigslist):
    result = analytics.build_series(airbnb, craigslist, "airbnb", "boroughs", "10Y")
    assert result["series"][0]["data"][0] == 100  # the 2003 Manhattan listing is excluded


def test_neighbourhood_summary_keeps_both_sources(airbnb, craigslist):
    table = analytics.summarize(airbnb, craigslist, "combined", "neighbourhood")
    rows = table.set_index("neighbourhood")

    assert rows.loc["Harlem", "breakeven_nights"] == 15
    assert rows.loc["Astoria", "rentals"] == 0
    assert pd.isna(rows.loc["Chelsea", "median_rent"])


@pytest.mark.parametrize("dataset", list(config.DATASETS))
@pytest.mark.parametrize("group_by", ["borough", "neighbourhood"])
def test_empty_summary_is_queryable(airbnb, craigslist, dataset, group_by):
    table = analytics.summarize(airbnb, craigslist, dataset, group_by, borough="Staten Island")
    columns = config.GROUP_COLUMNS[group_by] + config.DATASETS[dataset].summary_columns
    result = analytics.query_table(table, columns, q="anything")

    assert (result["total"], result["rows"], result["total_pages"]) == (0, [], 1)


_COLUMNS = (config.Column("title", "Listing", "text"), config.Column("price", "Rent", "currency"))


@pytest.mark.parametrize("sort_dir, expected", [("asc", [1600.0, 3000.0, None]),
                                                ("desc", [3000.0, 1600.0, None])])
def test_missing_values_sort_last(craigslist, sort_dir, expected):
    result = analytics.query_table(craigslist, _COLUMNS, sort_by="price", sort_dir=sort_dir)
    assert [row["price"] for row in result["rows"]] == expected


def test_text_sort_ignores_case(airbnb):
    result = analytics.query_table(airbnb, _COLUMNS, sort_by="title")
    assert [row["title"] for row in result["rows"]] == [
        "Cozy room", "Park view", "quiet studio", "Sunny loft"
    ]


def test_pagination_clamps_to_last_page(airbnb):
    result = analytics.query_table(airbnb, _COLUMNS, page=99, page_size=3)
    assert (result["page"], result["total_pages"], len(result["rows"])) == (2, 2, 1)


def test_search_is_literal_and_combines_with_filters(craigslist):
    result = analytics.query_table(craigslist, _COLUMNS, q=" (NO FEE) ", borough="Brooklyn")
    assert [row["title"] for row in result["rows"]] == ["Room (no fee)"]


def test_unknown_sort_column_is_rejected(airbnb):
    with pytest.raises(ValueError):
        analytics.query_table(airbnb, _COLUMNS, sort_by="nope")


def test_analytics_do_not_mutate_inputs(airbnb, craigslist):
    before = airbnb.copy(), craigslist.copy()

    analytics.build_kpis(airbnb, craigslist, borough="Manhattan")
    analytics.build_series(airbnb, craigslist, borough="Manhattan")
    analytics.summarize(airbnb, craigslist, "combined", "neighbourhood")
    analytics.query_table(airbnb, _COLUMNS, sort_by="price", sort_dir="desc")

    pd.testing.assert_frame_equal(airbnb, before[0])
    pd.testing.assert_frame_equal(craigslist, before[1])


def test_parsing_and_normalization():
    parsed = data_loader.parse_number(pd.Series(["$1,234 ", "abc", None]))
    assert parsed.iloc[0] == 1234
    assert parsed.iloc[1:].isna().all()
    assert data_loader.normalize_borough(" brookln ") == "Brooklyn"
    assert data_loader.normalize_borough("Jersey City") is None
    assert data_loader.normalize_room_type("PRIVATE ROOM") == "Private room"
    assert data_loader.normalize_room_type(float("nan")) is None


def test_airbnb_csv_loads_and_backs_the_landing_claims():
    frame = data_loader.load_airbnb()

    assert len(frame) >= 102_000
    assert set(frame["borough"].dropna()) == set(config.BOROUGHS)
    assert frame["borough"].notna().all()
    assert frame["room_type"].notna().all()
    assert frame["neighbourhood"].nunique() >= 200
    np.testing.assert_allclose(frame["price"] * config.AIRBNB_PRICE_NIGHTS, frame["listed_price"])


def test_placeholder_rents_are_missing_not_dropped():
    frame = data_loader.load_craigslist()

    assert len(frame) == 2065
    assert frame["price"].isna().any()
    assert frame["price"].min() >= config.MIN_MONTHLY_RENT


def test_integrated_breakeven_matches_the_csv_ratio():
    raw = pd.read_csv(config.DATA_DIR / config.DATASETS["combined"].filename)
    frame = data_loader.load_integrated()
    priced = frame["price"].notna()

    # Phase 2 wrote the column with a divisor of 5; rescale if the config differs.
    np.testing.assert_allclose(
        frame.loc[priced, "breakeven_nights"] * 5 / config.AIRBNB_PRICE_NIGHTS,
        raw.loc[priced, "rent_vs_airbnb_ratio"],
    )
