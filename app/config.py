"""Paths, constants and per-dataset configuration."""

from dataclasses import dataclass
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent
DATA_DIR = APP_DIR.parent
TEMPLATES_DIR = APP_DIR / "templates"
STATIC_DIR = APP_DIR / "static"

APP_NAME = "NYC Rent Pulse"
REPO_URL = "https://github.com/kenakeny/NYC-rent-listings"

BOROUGHS = ("Manhattan", "Brooklyn", "Queens", "Bronx", "Staten Island")
ROOM_TYPES = ("Entire home/apt", "Private room", "Shared room", "Hotel room")

# Phase2.ipynb treats the Airbnb `price` column as covering 5 nights and divides by 5
# to get a nightly rate (its `rent_vs_airbnb_ratio` column depends on this). The repo
# has no data dictionary that confirms it. Set to 1 if `price` is already per night.
AIRBNB_PRICE_NIGHTS = 5

# Craigslist rows include placeholder prices ($1, $2) and weekly rates. Prices below
# this are not treated as monthly rents.
MIN_MONTHLY_RENT = 500

# Trailing window of construction years, counted back from the newest year in the data.
RANGE_YEARS = {"10Y": 10, "25Y": 25, "All": None}

PAGE_SIZES = (10, 25, 50)
PAGE_SIZE_DEFAULT = 25
PAGE_SIZE_MAX = 100


@dataclass(frozen=True)
class Column:
    key: str
    label: str
    type: str  # "text" | "integer" | "year" | "currency" | "decimal"


@dataclass(frozen=True)
class Dataset:
    label: str
    filename: str
    columns: tuple[Column, ...]  # listing-level table
    summary_columns: tuple[Column, ...]  # borough / neighbourhood roll-up


_BOROUGH = Column("borough", "Borough", "text")
_NEIGHBOURHOOD = Column("neighbourhood", "Neighbourhood", "text")
# Grouping keys (and leading columns) for the roll-up tables.
GROUP_COLUMNS = {"borough": (_BOROUGH,), "neighbourhood": (_BOROUGH, _NEIGHBOURHOOD)}

_LISTING = (
    Column("title", "Listing", "text"),
    _BOROUGH,
    _NEIGHBOURHOOD,
    Column("room_type", "Room type", "text"),
)
_AIRBNB_SUMMARY = (
    Column("airbnb_listings", "Airbnb listings", "integer"),
    Column("median_nightly", "Median nightly", "currency"),
)
_RENT_SUMMARY = (
    Column("rentals", "Rentals", "integer"),
    Column("median_rent", "Median rent", "currency"),
)

DATASETS = {
    "combined": Dataset(
        label="Combined Market",
        filename="airbnb_with_rental_data1.csv",
        columns=(
            *_LISTING,
            Column("price", "Monthly rent", "currency"),
            Column("area_nightly", "Borough avg nightly", "currency"),
            Column("breakeven_nights", "Break-even nights", "decimal"),
        ),
        summary_columns=(
            *_AIRBNB_SUMMARY,
            *_RENT_SUMMARY,
            Column("breakeven_nights", "Break-even nights", "decimal"),
        ),
    ),
    "airbnb": Dataset(
        label="Airbnb Short-Term",
        filename="airbnb_cleaned.csv",
        columns=(
            *_LISTING,
            Column("year", "Built", "year"),
            Column("listed_price", "Listed price", "currency"),
            Column("price", "Nightly rate", "currency"),
            Column("rating", "Rating", "decimal"),
        ),
        summary_columns=_AIRBNB_SUMMARY,
    ),
    "craigslist": Dataset(
        label="Craigslist Long-Term",
        filename="Craigslist_Cleaned.csv",
        columns=(*_LISTING, Column("price", "Monthly rent", "currency")),
        summary_columns=_RENT_SUMMARY,
    ),
}

DEFAULT_DATASET = "combined"
