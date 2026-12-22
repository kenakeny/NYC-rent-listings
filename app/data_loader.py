"""Cached CSV loading, normalized into one column vocabulary across datasets.

The returned frames are shared between requests: treat them as read-only.
"""

from functools import lru_cache

import pandas as pd

from app import config

_BOROUGH_ALIASES = {
    "manhattan": "Manhattan",
    "manhatan": "Manhattan",
    "mnh": "Manhattan",
    "brooklyn": "Brooklyn",
    "brookln": "Brooklyn",
    "brk": "Brooklyn",
    "queens": "Queens",
    "que": "Queens",
    "bronx": "Bronx",
    "the bronx": "Bronx",
    "brx": "Bronx",
    "staten island": "Staten Island",
    "stn": "Staten Island",
}

_ROOM_TYPE_ALIASES = {
    **{name.lower(): name for name in config.ROOM_TYPES},
    "entire home": "Entire home/apt",
    "entire apt": "Entire home/apt",
    "hotel": "Hotel room",
}


def parse_number(values: pd.Series) -> pd.Series:
    """Floats from numeric or "$1,234"-style text columns; anything unparseable is NaN."""
    if not pd.api.types.is_numeric_dtype(values):
        values = values.astype(str).str.replace(r"[$,\s]", "", regex=True)
    return pd.to_numeric(values, errors="coerce").astype(float)


def normalize_borough(value: object) -> str | None:
    if not isinstance(value, str):
        return None
    return _BOROUGH_ALIASES.get(value.strip().lower())


def normalize_room_type(value: object) -> str | None:
    if not isinstance(value, str):
        return None
    return _ROOM_TYPE_ALIASES.get(value.strip().lower())


def _text(values: pd.Series) -> pd.Series:
    return values.fillna("").astype(str).str.strip().replace("", "Unknown")


def _whole(values: pd.Series) -> pd.Series:
    return parse_number(values).round().astype("Int64")


def _read(dataset: str, columns: list[str]) -> pd.DataFrame:
    path = config.DATA_DIR / config.DATASETS[dataset].filename
    return pd.read_csv(path, usecols=columns, low_memory=False)


def _listing_frame(raw: pd.DataFrame, *, id_col: str, title_col: str, borough_col: str,
                   room_col: str) -> pd.DataFrame:
    """The columns every dataset shares, plus a lowercase haystack for search."""
    frame = pd.DataFrame(
        {
            "id": raw[id_col].astype(str),
            "title": _text(raw[title_col]),
            "borough": raw[borough_col].map(normalize_borough),
            "neighbourhood": _text(raw["neighbourhood"]),
            "room_type": raw[room_col].map(normalize_room_type),
        }
    )
    frame["search_text"] = (
        frame["title"]
        .str.cat([frame["neighbourhood"], frame["borough"].fillna("")], sep=" ")
        .str.lower()
    )
    return frame


def _monthly_rent(values: pd.Series) -> pd.Series:
    rent = parse_number(values)
    return rent.where(rent >= config.MIN_MONTHLY_RENT)


@lru_cache(maxsize=1)
def load_airbnb() -> pd.DataFrame:
    raw = _read(
        "airbnb",
        ["id", "NAME", "neighbourhood group", "neighbourhood", "room type",
         "Construction year", "price", "review rate number"],
    )
    frame = _listing_frame(
        raw, id_col="id", title_col="NAME", borough_col="neighbourhood group", room_col="room type"
    )
    listed = parse_number(raw["price"])
    frame["year"] = _whole(raw["Construction year"])
    frame["listed_price"] = listed
    frame["price"] = listed / config.AIRBNB_PRICE_NIGHTS
    frame["rating"] = parse_number(raw["review rate number"])
    return frame


@lru_cache(maxsize=1)
def load_craigslist() -> pd.DataFrame:
    raw = _read("craigslist", ["pid", "title", "price", "borough", "room_type", "neighbourhood"])
    frame = _listing_frame(
        raw, id_col="pid", title_col="title", borough_col="borough", room_col="room_type"
    )
    frame["price"] = _monthly_rent(raw["price"])
    return frame


@lru_cache(maxsize=1)
def load_integrated() -> pd.DataFrame:
    raw = _read(
        "combined",
        ["pid", "title", "price", "borough", "room_type", "neighbourhood", "airbnb_price_boro"],
    )
    frame = _listing_frame(
        raw, id_col="pid", title_col="title", borough_col="borough", room_col="room_type"
    )
    frame["price"] = _monthly_rent(raw["price"])
    nightly = parse_number(raw["airbnb_price_boro"]) / config.AIRBNB_PRICE_NIGHTS
    frame["area_nightly"] = nightly.where(nightly > 0)
    # Same definition as the CSV's `rent_vs_airbnb_ratio`, recomputed so that
    # AIRBNB_PRICE_NIGHTS and the rent floor stay the single source of truth.
    frame["breakeven_nights"] = frame["price"] / frame["area_nightly"]
    return frame


_LOADERS = {"airbnb": load_airbnb, "craigslist": load_craigslist, "combined": load_integrated}


def load(dataset: str) -> pd.DataFrame:
    return _LOADERS[dataset]()
