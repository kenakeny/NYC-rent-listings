# NYC Airbnb & Rental Market Analysis — Group 13

[![CI](https://github.com/kenakeny/NYC-rent-listings/actions/workflows/ci.yml/badge.svg)](https://github.com/kenakeny/NYC-rent-listings/actions/workflows/ci.yml)

A two-phase data science project that explores NYC short-term (Airbnb) and long-term (Craigslist) rental markets, covering data collection, cleaning, integration, and exploratory analysis.

---

## Quick Start (web app)

A FastAPI app with a landing page (`/`) and an analytics dashboard (`/dashboard`) over the datasets in this repository. Requires Python 3.10+.

```bash
pip install -r requirements.txt
uvicorn app.main:app --reload
```

Open <http://127.0.0.1:8000>. Interactive API docs are at `/docs`. Run the tests with `pytest tests -q`.

| Endpoint | Returns |
|----------|---------|
| `/api/health` | Status and row count per dataset |
| `/api/filters` | Datasets, boroughs, room types, chart ranges |
| `/api/kpis` | Four headline metrics with deltas against a citywide baseline |
| `/api/series` | Chart data: by construction year or by borough |
| `/api/table` | Searchable, sortable, paginated listings or borough / neighbourhood summaries |

Things to know when reading the numbers:

- **Nightly rate** is the Airbnb `price` column divided by 5, following the Phase 2 analysis. The repository has no data dictionary confirming this; change `AIRBNB_PRICE_NIGHTS` in `app/config.py` if `price` is already per night.
- **Airbnb prices are spread almost evenly** between $50 and $1,200, so differences between boroughs or construction years are small and should not be read as market signal.
- **Craigslist prices under $500** (placeholders and weekly rates) are excluded from rent statistics.
- The chart loads Chart.js from the jsDelivr CDN; the underlying numbers stay available under "View chart data" without it.

---

## Project Structure

```
.
├── app/                         # FastAPI web app (landing page + dashboard)
├── tests/                       # Analytics and API tests
├── requirements.txt             # Web app and test dependencies
├── Phase1.ipynb                 # Phase 1: Airbnb data cleaning & EDA
├── Phase2.ipynb                 # Phase 2: Craigslist scraping, integration & EDA
├── ScrapeCraigslist.py          # Playwright scraper for Craigslist NYC apartments
├── Airbnb_Open_Data.csv         # Raw Airbnb open dataset (~102k listings)
├── airbnb_cleaned.csv           # Cleaned Airbnb dataset (output of Phase 1)
├── nyc_apartments.csv           # Raw Craigslist listings (output of scraper)
├── Craigslist_Cleaned.csv       # Cleaned Craigslist dataset
├── airbnb_with_rental_data1.csv # Integrated Airbnb + Craigslist dataset
└── q*.png                       # Exported visualisation figures
```

---

## Phase 1 — Airbnb Dataset Cleaning & EDA

**Notebook:** `Phase1.ipynb`  
**Source data:** `Airbnb_Open_Data.csv` (~102,000 NYC Airbnb listings)

### Cleaning steps
- Dropped zero-variance and irrelevant columns (`country`, `lat`, `long`, `license`, `house_rules`)
- Converted `price` and `service fee` from `"$1,234"` strings to floats
- Imputed missing values using domain logic (median for numeric columns, mode for cancellation policy, lookup dictionary for neighbourhood/borough)
- Fixed borough name typos (`brookln` → `Brooklyn`, `manhatan` → `Manhattan`)
- Clipped outliers to logical bounds (e.g. `availability 365` → [0, 365], `minimum nights` → [1, 30])
- Ordinal-encoded `cancellation_policy` (flexible=0, moderate=1, strict=2)

### EDA questions answered (12 total)
| # | Question |
|---|----------|
| 1 | How does service fee change across room types? |
| 2 | How do listing prices relate to review score, cancellation policy, and availability? |
| 3 | How does entire home price compare across neighbourhood groups? |
| 4 | Are there pricing patterns across NYC boroughs and room types? |
| 5 | How do single-listing and multi-listing hosts differ in availability? |
| 6 | Are there trends in review activity across neighbourhoods? |
| 7 | How does the number of reviews affect listing price by room type? |
| 8 | How does availability relate to review scores across boroughs? |
| 9 | How do prices vary between single and multi-listing hosts across boroughs? |
| 10 | How does price evolve across neighbourhood groups? |
| 11 | Are entire homes significantly more expensive than private rooms? |
| 12 | Which areas show the most variation in availability? |

---

## Phase 2 — Craigslist Scraping, Integration & EDA

**Notebook:** `Phase2.ipynb`  
**Scraper:** `ScrapeCraigslist.py`

### Data collection
`ScrapeCraigslist.py` uses **Playwright** to scrape Craigslist apartment listings across all five NYC boroughs (Manhattan, Brooklyn, Queens, Bronx, Staten Island). Price ranges are segmented per borough to maximise listing coverage within Craigslist's result limits.

```bash
pip install playwright pandas
playwright install chromium
python ScrapeCraigslist.py   # outputs nyc_apartments.csv
```

### Cleaning & integration steps
- Decoded Craigslist area codes (`mnh`, `brk`, `que`, `brx`, `stn`) to full borough names
- Parsed prices with regex; classified room types from listing titles
- Extracted neighbourhood names from location strings; fell back to borough-level matching
- Merged Craigslist listings with Airbnb neighbourhood- and borough-level summary statistics (mean price, availability, review scores, listing density)
- Filled unmatched neighbourhoods with borough-level averages

### EDA questions answered (8 total)
| # | Question |
|---|----------|
| 1 | How does average Airbnb price relate to rent listing volume across boroughs? |
| 2 | Does the rent-vs-Airbnb price ratio vary across room types? |
| 3 | Is Airbnb minimum nights per neighbourhood related to rent listing count? |
| 4 | Does the distribution of room types shift across boroughs? |
| 5 | Is Airbnb rating indicative of average rent price across boroughs? |
| 6 | Are some boroughs more or less represented in Airbnb vs. rent markets? |
| 7 | Is Airbnb listing count related to rent listing count per borough? |
| 8 | Does Airbnb listing count per borough relate to average rent price? |

---

## Requirements

For the notebooks and scraper (the web app uses `requirements.txt`):

```
pandas
numpy
matplotlib
seaborn
scipy
playwright
```

Install all dependencies:

```bash
pip install pandas numpy matplotlib seaborn scipy playwright
playwright install chromium
```

---

## Running the Project

1. **Phase 1** — Open and run `Phase1.ipynb` with `Airbnb_Open_Data.csv` in the same directory. Outputs `airbnb_cleaned.csv`.

2. **Scrape Craigslist** — Run `ScrapeCraigslist.py` to produce `nyc_apartments.csv` (optional: a pre-scraped copy may already be present).

3. **Phase 2** — Open and run `Phase2.ipynb`. Requires both `airbnb_cleaned.csv` and `nyc_apartments.csv`. Outputs `airbnb_with_rental_data1.csv`.

---


