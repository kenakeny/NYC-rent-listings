"""Pure analytics over the normalized frames from data_loader: no I/O, no mutation."""

import math
from collections.abc import Sequence

import pandas as pd

from app import config

MISSING = "—"

_COUNT_KEYS = {
    "combined": ("airbnb_listings", "rentals"),
    "airbnb": ("airbnb_listings",),
    "craigslist": ("rentals",),
}
_COUNT_SOURCE = {"combined": "Airbnb + Craigslist", "airbnb": "Airbnb", "craigslist": "Craigslist"}


def filter_frame(
    frame: pd.DataFrame, borough: str | None = None, room_type: str | None = None, q: str = ""
) -> pd.DataFrame:
    mask = pd.Series(True, index=frame.index)
    if borough:
        mask &= frame["borough"].eq(borough)
    if room_type:
        mask &= frame["room_type"].eq(room_type)
    needle = q.strip().lower()
    if needle:
        mask &= frame["search_text"].str.contains(needle, regex=False, na=False)
    return frame[mask]


def median_or_none(values: pd.Series) -> float | None:
    median = values.median()
    return None if pd.isna(median) else float(median)


def format_value(value: float | None, unit: str) -> str:
    if value is None or pd.isna(value):
        return MISSING
    if unit == "currency":
        return f"${value:,.0f}"
    if unit == "decimal":
        return f"{value:.1f}"
    return f"{value:,.0f}"


def compare(value: float | None, baseline: float | None) -> tuple[float | None, str]:
    """Percentage difference from the baseline and its direction (up / down / flat)."""
    if value is None or not baseline:
        return None, "flat"
    pct = round((value - baseline) / baseline * 100, 1)
    return pct, "up" if pct > 0 else "down" if pct < 0 else "flat"


def market_stats(
    airbnb: pd.DataFrame,
    craigslist: pd.DataFrame,
    borough: str | None = None,
    room_type: str | None = None,
) -> dict:
    listings = filter_frame(airbnb, borough, room_type)
    rentals = filter_frame(craigslist, borough, room_type)
    nightly = median_or_none(listings["price"])
    rent = median_or_none(rentals["price"])
    return {
        "airbnb_listings": len(listings),
        "rentals": len(rentals),
        "priced_rentals": int(rentals["price"].count()),
        "median_nightly": nightly,
        "median_rent": rent,
        "breakeven_nights": rent / nightly if rent is not None and nightly else None,
    }


def _kpi(key, label, value, baseline, unit, comparison, caption) -> dict:
    delta_pct, direction = compare(value, baseline)
    return {
        "key": key,
        "label": label,
        "value": value,
        "formatted": format_value(value, unit),
        "delta_pct": delta_pct,
        "delta_direction": direction,
        "comparison": comparison,
        "caption": caption,
    }


def build_kpis(
    airbnb: pd.DataFrame,
    craigslist: pd.DataFrame,
    dataset: str = config.DEFAULT_DATASET,
    borough: str | None = None,
    room_type: str | None = None,
) -> list[dict]:
    """The four headline metrics for a selection, each compared with a citywide baseline.

    Medians and break-even compare with the whole city (every borough and room type).
    A borough's listing count is always below the city total, so counts compare with
    the average borough for the same room type instead.

    Nightly rate is always Airbnb and rent is always Craigslist; `dataset` only
    changes which listings are counted.
    """

    def count(stats: dict) -> int:
        return sum(stats[key] for key in _COUNT_KEYS[dataset])

    current = market_stats(airbnb, craigslist, borough, room_type)
    citywide = market_stats(airbnb, craigslist)

    if borough:
        same_room_type = market_stats(airbnb, craigslist, room_type=room_type)
        count_baseline = count(same_room_type) / len(config.BOROUGHS)
        count_comparison = "vs. average borough"
    else:
        count_baseline = count(current)
        count_comparison = "vs. citywide"

    return [
        _kpi("total_listings", "Total Listings", count(current), count_baseline, "integer",
             count_comparison, _COUNT_SOURCE[dataset]),
        _kpi("median_nightly", "Median Airbnb Nightly Rate", current["median_nightly"],
             citywide["median_nightly"], "currency", "vs. citywide",
             f"Airbnb · {current['airbnb_listings']:,} listings"),
        _kpi("median_rent", "Median Monthly Rent", current["median_rent"],
             citywide["median_rent"], "currency", "vs. citywide",
             f"Craigslist · {current['priced_rentals']:,} rents"),
        _kpi("breakeven_nights", "Break-even Nights/Month", current["breakeven_nights"],
             citywide["breakeven_nights"], "decimal", "vs. citywide",
             "Median rent ÷ nightly rate"),
    ]


def year_window(airbnb: pd.DataFrame, range_key: str) -> list[int]:
    """Construction years covered by a range toggle, anchored at the newest year in the data."""
    years = airbnb["year"].dropna()
    if years.empty:
        return []
    oldest, newest = int(years.min()), int(years.max())
    span = config.RANGE_YEARS[range_key]
    if span:
        oldest = max(oldest, newest - span + 1)
    return list(range(oldest, newest + 1))


def _points(values: pd.Series) -> list[float | None]:
    return [None if pd.isna(value) else round(float(value), 2) for value in values]


def build_series(
    airbnb: pd.DataFrame,
    craigslist: pd.DataFrame,
    dataset: str = config.DEFAULT_DATASET,
    view: str = "trend",
    range_key: str = "All",
    borough: str | None = None,
    room_type: str | None = None,
) -> dict:
    """Chart data: a construction-year series ("trend") or a borough comparison ("boroughs").

    Craigslist rows have no construction year, so that dataset only has the comparison.
    The range toggle filters construction years and so only applies to Airbnb-only data.
    """
    trend_supported = dataset != "craigslist"
    if not trend_supported:
        view = "boroughs"
    range_supported = view == "trend" or dataset == "airbnb"

    listings = filter_frame(airbnb, room_type=room_type)
    years = year_window(airbnb, range_key if range_supported else "All")
    if range_supported:
        listings = listings[listings["year"].isin(years)]

    if view == "trend":

        def by_year(frame: pd.DataFrame) -> list[float | None]:
            return _points(frame.groupby("year")["price"].median().reindex(years))

        title = "Median Airbnb nightly rate by construction year"
        unit, x_label = "currency", "Construction year"
        labels = [str(year) for year in years]
        series = [{"name": "Citywide", "data": by_year(listings)}]
        if borough:
            series.insert(0, {"name": borough, "data": by_year(filter_frame(listings, borough))})
    else:
        boroughs = list(config.BOROUGHS)
        rentals = filter_frame(craigslist, room_type=room_type)
        nightly = listings.groupby("borough")["price"].median().reindex(boroughs)
        rent = rentals.groupby("borough")["price"].median().reindex(boroughs)
        name, values, unit, title = {
            "airbnb": ("Median nightly rate", nightly, "currency",
                       "Median Airbnb nightly rate by borough"),
            "craigslist": ("Median monthly rent", rent, "currency",
                           "Median Craigslist monthly rent by borough"),
            "combined": ("Break-even nights", rent / nightly, "decimal",
                         "Break-even nights per month by borough"),
        }[dataset]
        x_label, labels = "Borough", boroughs
        series = [{"name": name, "data": _points(values)}]

    return {
        "dataset": dataset,
        "view": view,
        "range": range_key,
        "range_supported": range_supported,
        "trend_supported": trend_supported,
        "title": title,
        "unit": unit,
        "x_label": x_label,
        "labels": labels,
        "highlight": borough,
        "series": series,
    }


def summarize(
    airbnb: pd.DataFrame,
    craigslist: pd.DataFrame,
    dataset: str,
    group_by: str,
    borough: str | None = None,
    room_type: str | None = None,
) -> pd.DataFrame:
    """One row per borough or neighbourhood with the metrics the dataset can provide."""
    keys = [column.key for column in config.GROUP_COLUMNS[group_by]]
    parts = []
    if dataset in ("combined", "airbnb"):
        grouped = filter_frame(airbnb, borough, room_type).groupby(keys)["price"]
        parts.append(grouped.agg(airbnb_listings="size", median_nightly="median").reset_index())
    if dataset in ("combined", "craigslist"):
        grouped = filter_frame(craigslist, borough, room_type).groupby(keys)["price"]
        parts.append(grouped.agg(rentals="size", median_rent="median").reset_index())

    # Outer join: places present in only one source stay visible rather than vanishing.
    table = parts[0] if len(parts) == 1 else parts[0].merge(parts[1], on=keys, how="outer")
    for column in ("airbnb_listings", "rentals"):
        if column in table:
            table[column] = table[column].fillna(0).astype(int)
    if dataset == "combined":
        table["breakeven_nights"] = table["median_rent"] / table["median_nightly"]

    haystack = table["borough"].astype(str)
    if "neighbourhood" in keys:
        haystack = haystack.str.cat(table["neighbourhood"].astype(str), sep=" ")
    table["search_text"] = haystack.str.lower()
    return table


def _sort_key(values: pd.Series) -> pd.Series:
    return values.str.lower() if pd.api.types.is_string_dtype(values) else values


def query_table(
    frame: pd.DataFrame,
    columns: Sequence[config.Column],
    *,
    sort_by: str = "",
    sort_dir: str = "asc",
    page: int = 1,
    page_size: int = config.PAGE_SIZE_DEFAULT,
    q: str = "",
    borough: str | None = None,
    room_type: str | None = None,
) -> dict:
    """Filter, search, sort and paginate. Raises ValueError for an unknown sort column."""
    keys = [column.key for column in columns]
    sort_by = sort_by or keys[0]
    if sort_by not in keys:
        raise ValueError(f"sort_by must be one of: {', '.join(keys)}")

    matches = filter_frame(frame, borough, room_type, q).sort_values(
        sort_by,
        ascending=sort_dir == "asc",
        na_position="last",
        kind="mergesort",
        key=_sort_key,
    )
    total = len(matches)
    total_pages = max(1, math.ceil(total / page_size))
    page = min(max(page, 1), total_pages)
    window = matches.iloc[(page - 1) * page_size : page * page_size][keys]

    return {
        "columns": list(columns),
        "rows": window.astype(object).where(window.notna(), None).to_dict(orient="records"),
        "total": total,
        "page": page,
        "page_size": page_size,
        "total_pages": total_pages,
        "sort_by": sort_by,
        "sort_dir": sort_dir,
    }


def build_overview(
    airbnb: pd.DataFrame, craigslist: pd.DataFrame, integrated: pd.DataFrame
) -> dict:
    """Numbers shown on the landing page, so none of them are hard-coded in the template."""
    citywide = market_stats(airbnb, craigslist)
    boroughs = (
        summarize(airbnb, craigslist, "combined", "borough")
        .dropna(subset=["median_rent", "median_nightly"])
        .sort_values("median_rent", ascending=False)
        .to_dict(orient="records")
    )

    rent_gap = None
    if len(boroughs) >= 2:
        high, low = boroughs[0], boroughs[-1]
        rent_gap = {
            "high": high,
            "low": low,
            "gap_pct": round((high["median_rent"] / low["median_rent"] - 1) * 100),
        }

    return {
        **citywide,
        "integrated_rows": len(integrated),
        "boroughs": boroughs,
        "rent_gap": rent_gap,
    }
