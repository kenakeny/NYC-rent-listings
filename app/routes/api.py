"""JSON API. Handlers parse the request and hand cached frames to the analytics functions."""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query

from app import analytics, config, data_loader, schemas

router = APIRouter(prefix="/api", tags=["api"])


@dataclass(frozen=True)
class MarketFilters:
    dataset: str
    borough: str | None
    room_type: str | None


def _choice(raw: str, normalize: Callable[[str], str | None], name: str) -> str | None:
    """Empty or "all" means unfiltered; anything unrecognised is a client error."""
    if raw.strip().lower() in ("", "all"):
        return None
    value = normalize(raw)
    if value is None:
        raise HTTPException(status_code=422, detail=f"Unknown {name}: {raw!r}")
    return value


def market_filters(
    dataset: schemas.DatasetKey = config.DEFAULT_DATASET,
    borough: str = "",
    room_type: str = "",
) -> MarketFilters:
    return MarketFilters(
        dataset=dataset,
        borough=_choice(borough, data_loader.normalize_borough, "borough"),
        room_type=_choice(room_type, data_loader.normalize_room_type, "room_type"),
    )


Filters = Annotated[MarketFilters, Depends(market_filters)]


@router.get("/health", response_model=schemas.HealthResponse)
def health():
    rows = {key: len(data_loader.load(key)) for key in config.DATASETS}
    return {"status": "ok", "datasets": rows}


@router.get("/filters", response_model=schemas.FiltersResponse)
def filter_options():
    return {
        "datasets": [{"value": key, "label": d.label} for key, d in config.DATASETS.items()],
        "default_dataset": config.DEFAULT_DATASET,
        "boroughs": config.BOROUGHS,
        "room_types": config.ROOM_TYPES,
        "ranges": list(config.RANGE_YEARS),
    }


@router.get("/kpis", response_model=schemas.KpiResponse)
def kpis(filters: Filters):
    return {
        "dataset": filters.dataset,
        "borough": filters.borough,
        "room_type": filters.room_type,
        "kpis": analytics.build_kpis(
            data_loader.load_airbnb(),
            data_loader.load_craigslist(),
            filters.dataset,
            filters.borough,
            filters.room_type,
        ),
    }


@router.get("/series", response_model=schemas.SeriesResponse)
def series(
    filters: Filters,
    view: schemas.ViewKey = "trend",
    range_key: Annotated[schemas.RangeKey, Query(alias="range")] = "All",
):
    return analytics.build_series(
        data_loader.load_airbnb(),
        data_loader.load_craigslist(),
        filters.dataset,
        view,
        range_key,
        filters.borough,
        filters.room_type,
    )


@router.get("/table", response_model=schemas.TableResponse)
def table(
    filters: Filters,
    sort_by: str = "",
    sort_dir: schemas.SortDir = "asc",
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=config.PAGE_SIZE_MAX)] = config.PAGE_SIZE_DEFAULT,
    q: Annotated[str, Query(max_length=100)] = "",
    group_by: schemas.GroupBy = "none",
):
    dataset = config.DATASETS[filters.dataset]
    if group_by == "none":
        frame = data_loader.load(filters.dataset)
        columns = dataset.columns
        borough, room_type = filters.borough, filters.room_type
    else:
        frame = analytics.summarize(
            data_loader.load_airbnb(),
            data_loader.load_craigslist(),
            filters.dataset,
            group_by,
            filters.borough,
            filters.room_type,
        )
        columns = config.GROUP_COLUMNS[group_by] + dataset.summary_columns
        borough = room_type = None  # already applied before aggregating

    try:
        return analytics.query_table(
            frame,
            columns,
            sort_by=sort_by,
            sort_dir=sort_dir,
            page=page,
            page_size=page_size,
            q=q,
            borough=borough,
            room_type=room_type,
        )
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
