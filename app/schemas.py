"""Response models and the accepted values for API query parameters."""

from typing import Literal

from pydantic import BaseModel, ConfigDict

DatasetKey = Literal["combined", "airbnb", "craigslist"]
RangeKey = Literal["10Y", "25Y", "All"]
ViewKey = Literal["trend", "boroughs"]
SortDir = Literal["asc", "desc"]
GroupBy = Literal["none", "borough", "neighbourhood"]
Direction = Literal["up", "down", "flat"]


class HealthResponse(BaseModel):
    status: Literal["ok"]
    datasets: dict[str, int]


class Option(BaseModel):
    value: str
    label: str


class FiltersResponse(BaseModel):
    datasets: list[Option]
    default_dataset: DatasetKey
    boroughs: list[str]
    room_types: list[str]
    ranges: list[RangeKey]


class Kpi(BaseModel):
    key: str
    label: str
    value: float | None
    formatted: str
    delta_pct: float | None
    delta_direction: Direction
    comparison: str
    caption: str


class KpiResponse(BaseModel):
    dataset: DatasetKey
    borough: str | None
    room_type: str | None
    kpis: list[Kpi]


class SeriesLine(BaseModel):
    name: str
    data: list[float | None]


class SeriesResponse(BaseModel):
    dataset: DatasetKey
    view: ViewKey
    range: RangeKey
    range_supported: bool
    trend_supported: bool
    title: str
    unit: Literal["currency", "decimal"]
    x_label: str
    labels: list[str]
    highlight: str | None
    series: list[SeriesLine]


class TableColumn(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    key: str
    label: str
    type: Literal["text", "integer", "year", "currency", "decimal"]


class TableResponse(BaseModel):
    columns: list[TableColumn]
    rows: list[dict[str, str | int | float | None]]
    total: int
    page: int
    page_size: int
    total_pages: int
    sort_by: str
    sort_dir: SortDir
