"""Server-rendered pages."""

from functools import partial

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

from app import analytics, config, data_loader

router = APIRouter(include_in_schema=False)

templates = Jinja2Templates(directory=config.TEMPLATES_DIR)
for unit in ("currency", "decimal", "integer"):
    templates.env.filters[unit] = partial(analytics.format_value, unit=unit)
templates.env.globals.update(
    app_name=config.APP_NAME,
    repo_url=config.REPO_URL,
    price_nights=config.AIRBNB_PRICE_NIGHTS,
    min_rent=config.MIN_MONTHLY_RENT,
)


@router.get("/", response_class=HTMLResponse)
def landing(request: Request):
    overview = analytics.build_overview(
        data_loader.load_airbnb(),
        data_loader.load_craigslist(),
        data_loader.load_integrated(),
    )
    return templates.TemplateResponse(request, "landing.html", {"overview": overview})


@router.get("/dashboard", response_class=HTMLResponse)
def dashboard(request: Request, dataset: str = config.DEFAULT_DATASET):
    context = {
        "datasets": config.DATASETS,
        "active_dataset": dataset if dataset in config.DATASETS else config.DEFAULT_DATASET,
        "boroughs": config.BOROUGHS,
        "room_types": config.ROOM_TYPES,
        "ranges": list(config.RANGE_YEARS),
        "page_sizes": config.PAGE_SIZES,
        "default_page_size": config.PAGE_SIZE_DEFAULT,
    }
    return templates.TemplateResponse(request, "dashboard.html", context)
