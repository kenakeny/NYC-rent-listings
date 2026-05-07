import pandas as pd
import time
from playwright.sync_api import sync_playwright

SEARCHES = [
    # Manhattan
    ("mnh", 0, 2000),
    ("mnh", 2000, 3500),
    ("mnh", 3500, 5000),
    ("mnh", 5000, 99999),
    # Brooklyn
    ("brk", 0, 2000),
    ("brk", 2000, 2500),
    ("brk", 2500, 3000),
    ("brk", 3000, 4000),
    ("brk", 4000, 99999),
    # Queens
    ("que", 0, 1800),
    ("que", 1800, 2500),
    ("que", 2500, 3500),
    ("que", 3500, 99999),
    # Bronx
    ("brx", 0, 2000),
    ("brx", 2000, 99999),
    # Staten Island
    ("stn", 0, 99999),
]

all_data = []
seen_pids = set()

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)

    for area, min_p, max_p in SEARCHES:
        url = f"https://newyork.craigslist.org/search/{area}/apa?min_price={min_p}&max_price={max_p}"
        print(f"\n--- Scraping: {area} ${min_p}-${max_p} ({url}) ---")

        page = browser.new_page()
        page.goto(url, wait_until="networkidle")
        time.sleep(3)

        no_new_count = 0

        while True:
            items = page.query_selector_all("div[data-pid]")
            new_items = 0

            for item in items:
                pid = item.get_attribute("data-pid")
                if not pid or pid in seen_pids:
                    continue
                seen_pids.add(pid)

                title_el = item.query_selector("a.posting-title span.label")
                price_el = item.query_selector(".priceinfo")
                location_el = item.query_selector(".result-location")
                url_el = item.query_selector("a.posting-title")

                title = title_el.inner_text().strip() if title_el else None
                if title:
                    all_data.append({
                        "pid":      pid,
                        "area":     area,
                        "title":    title,
                        "price":    price_el.inner_text().strip() if price_el else None,
                        "location": location_el.inner_text().strip() if location_el else None,
                        "url":      url_el.get_attribute("href") if url_el else None,
                    })
                    new_items += 1

            print(
                f"  DOM: {len(items)} | New: {new_items} | Total collected: {len(all_data)}")

            if new_items == 0:
                no_new_count += 1
                if no_new_count >= 3:
                    print(f"  Done with {area} ${min_p}-${max_p}.")
                    break
            else:
                no_new_count = 0

            page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
            time.sleep(3)

        page.close()

    browser.close()

print(f"\nTotal collected: {len(all_data)}")
df = pd.DataFrame(all_data)
df.to_csv("nyc_apartments.csv", index=False)
print("Saved to nyc_apartments.csv")
