import pytest
from fastapi.testclient import TestClient

from app import config
from app.main import create_app


@pytest.fixture(scope="module")
def client():
    with TestClient(create_app()) as test_client:
        yield test_client


def _get(client, url, status=200):
    response = client.get(url)
    assert response.status_code == status, response.text
    return response


def test_landing_page_sections_are_in_order(client):
    html = _get(client, "/").text

    markers = [
        'class="nav"', 'class="wrap hero"', 'class="coverage"', 'id="features"',
        'id="how-it-works"', 'class="insight card"', 'id="views-title"', 'id="faq"',
        'class="footer"',
    ]
    positions = [html.index(marker) for marker in markers]
    assert positions == sorted(positions)
    for dataset in config.DATASETS:
        assert f'href="/dashboard?dataset={dataset}"' in html
    assert html.count("<details") == 4


def test_dashboard_preselects_requested_dataset(client):
    assert 'value="airbnb" selected' in _get(client, "/dashboard?dataset=airbnb").text
    assert 'value="combined" selected' in _get(client, "/dashboard?dataset=bogus").text
    assert 'id="kpis"' in _get(client, "/dashboard").text


@pytest.mark.parametrize("path", [
    "css/tokens.css", "css/landing.css", "css/dashboard.css", "js/landing.js", "js/dashboard.js",
])
def test_static_assets_are_served(client, path):
    _get(client, f"/static/{path}")


def test_health(client):
    body = _get(client, "/api/health").json()

    assert body["status"] == "ok"
    assert body["datasets"]["airbnb"] >= 102_000
    assert body["datasets"]["craigslist"] == body["datasets"]["combined"] == 2065


def test_filters(client):
    body = _get(client, "/api/filters").json()

    assert [option["value"] for option in body["datasets"]] == list(config.DATASETS)
    assert body["boroughs"] == list(config.BOROUGHS)
    assert body["ranges"] == ["10Y", "25Y", "All"]


def test_kpis(client):
    health = _get(client, "/api/health").json()["datasets"]
    body = _get(client, "/api/kpis").json()
    kpis = {kpi["key"]: kpi for kpi in body["kpis"]}

    assert len(kpis) == 4
    assert kpis["total_listings"]["value"] == health["airbnb"] + health["craigslist"]
    assert kpis["median_nightly"]["value"] > 0
    assert kpis["breakeven_nights"]["value"] > 0
    assert kpis["median_rent"]["formatted"].startswith("$")


def test_kpis_normalize_and_validate_filters(client):
    assert _get(client, "/api/kpis?borough=brookln").json()["borough"] == "Brooklyn"
    assert _get(client, "/api/kpis?borough=All").json()["borough"] is None
    _get(client, "/api/kpis?borough=Boston", status=422)
    _get(client, "/api/kpis?room_type=castle", status=422)
    _get(client, "/api/kpis?dataset=zillow", status=422)


def test_series(client):
    full = _get(client, "/api/series").json()
    assert full["view"] == "trend"
    assert len(full["labels"]) == len(full["series"][0]["data"])

    recent = _get(client, "/api/series?range=10Y&borough=Queens").json()
    assert len(recent["labels"]) == 10
    assert [line["name"] for line in recent["series"]] == ["Queens", "Citywide"]

    rentals = _get(client, "/api/series?dataset=craigslist").json()
    assert rentals["view"] == "boroughs"
    assert rentals["labels"] == list(config.BOROUGHS)

    _get(client, "/api/series?range=5Y", status=422)


@pytest.mark.parametrize("dataset", list(config.DATASETS))
def test_table_columns_and_paging(client, dataset):
    first = _get(client, f"/api/table?dataset={dataset}").json()
    second = _get(client, f"/api/table?dataset={dataset}&page=2").json()

    keys = [column.key for column in config.DATASETS[dataset].columns]
    assert [column["key"] for column in first["columns"]] == keys
    assert len(first["rows"]) == len(second["rows"]) == config.PAGE_SIZE_DEFAULT
    assert first["rows"] != second["rows"]


@pytest.mark.parametrize("dataset", list(config.DATASETS))
def test_table_sorts_descending(client, dataset):
    url = f"/api/table?dataset={dataset}&sort_by=price&sort_dir=desc&page_size=50"
    prices = [row["price"] for row in _get(client, url).json()["rows"]]

    assert prices == sorted(prices, reverse=True)


def test_table_search_and_filters(client):
    url = "/api/table?dataset=airbnb&q=harlem&borough=Manhattan&room_type=Private+room"
    body = _get(client, url).json()

    assert body["total"] > 0
    assert {row["borough"] for row in body["rows"]} == {"Manhattan"}
    assert {row["room_type"] for row in body["rows"]} == {"Private room"}
    _get(client, "/api/table?q=%28%5B")  # regex metacharacters are searched literally


@pytest.mark.parametrize("dataset", list(config.DATASETS))
@pytest.mark.parametrize("group_by", ["borough", "neighbourhood"])
def test_table_summaries(client, dataset, group_by):
    body = _get(client, f"/api/table?dataset={dataset}&group_by={group_by}").json()
    assert body["total"] >= 5

    # A selection that may match nothing must still be a valid response.
    _get(client, f"/api/table?dataset={dataset}&group_by={group_by}"
                 "&borough=Staten+Island&room_type=Hotel+room")


@pytest.mark.parametrize("query", [
    "sort_by=password", "page=0", "page_size=1000", "sort_dir=sideways", "group_by=planet",
])
def test_table_rejects_bad_parameters(client, query):
    _get(client, f"/api/table?{query}", status=422)
