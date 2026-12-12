"""Print a factual, dated snapshot. Review stdout before committing it to data/.

Maintenance only: pip install beautifulsoup4. No scraping runs in the app.
Run from the repository root: python -m scripts.refresh-market-prices
"""

from __future__ import annotations

import hashlib
import json
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from urllib.parse import urljoin
from urllib.request import Request, urlopen

from bs4 import BeautifulSoup

from greeninvest.core.equipment_catalogue import (
    inverter_output_kw,
    normalise_inverter_listing,
)


def page(url):
    request = Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urlopen(request, timeout=45) as response:
        return BeautifulSoup(response.read(), "html.parser")


def number(text):
    match = re.search(r"[\d,]+(?:\.\d+)?", text)
    return float(match[0].replace(",", "")) if match else None


def measure(text, unit):
    match = re.search(r"(\d+(?:\.\d+)?)\s*" + unit + r"\b", text, re.I)
    return float(match[1]) if match else None


def item(name, url, category, price, context="", rate=None):
    text = name + " " + context
    size = None
    kind = category
    reason = ""
    if category == "panel":
        size = measure(name, r"w(?:att)?s?")
        if rate is None and size:
            rate = price / size
        if not rate or not 10 <= rate <= 100:
            reason = "Missing or implausible per-watt price"
    elif category == "inverter":
        size = inverter_output_kw(name)
        kind = "hybrid" if "hybrid" in text.lower() else "pv_inverter"
        if "hybrid" not in text.lower() and not re.search(
            r"on.?grid|ongrid", text, re.I
        ):
            reason = "Off-grid or unspecified inverter type; not comparable to a grid-connected design"
    else:
        kind = "battery"
        size = measure(name, "kwh")
        volts, ah = measure(name, "v"), measure(name, "ah")
        if not size and volts and ah:
            size = volts * ah / 1000
        if not re.search(r"lifepo4|lithium.iron.phosphate", text, re.I):
            reason = "Chemistry is not confirmed LiFePO4; do not apply lithium performance assumptions"
        elif volts and volts < 40:
            reason = "Low-voltage battery; compatibility with the modelled storage inverter is not established"
    if category != "panel":
        rate = price / size if size else None
        if not size:
            reason = (
                reason
                or "Rated capacity is not stated; cannot safely convert the price"
            )
    product = {
        "id": hashlib.sha256((url + name).encode()).hexdigest()[:16],
        "name": name,
        "kind": kind,
        "source_url": url,
        "price_pkr": price,
        "capacity": size,
        "unit": "W" if category == "panel" else "kWh" if kind == "battery" else "kW",
        "rate": round(rate, 6) if rate else None,
        "eligible": not reason,
        "exclusion_reason": reason,
    }
    normalise_inverter_listing(product)
    return product


def wordpress(url, category):
    soup = page(url)
    result = []
    for card in soup.select("li.product"):
        title = card.select_one("h2 a")
        prices = card.select(".woocommerce-Price-amount")
        if not title or not prices:
            continue
        row = item(
            title.get_text(" ", strip=True),
            title["href"],
            category,
            number(prices[-1].get_text()),
            " ".join(card.get("class", [])),
        )
        if "outofstock" in card.get("class", []):
            row.update(eligible=False, exclusion_reason="Out of stock")
        result.append(row)
    return result


def solarprice(category, route):
    url = "https://www.solarprice.pk/" + route
    soup = page(url)
    rows = []
    for link in soup.find_all("a", string=lambda text: text and "View Specs" in text):
        card = link.parent.parent
        title = card.find("h3")
        if not title:
            raise ValueError("Source markup changed: missing product title")
        text = card.get_text(" ", strip=True)
        match = re.search(r"Rs\.\s*([\d,]+(?:\.\d+)?)", text)
        if not match:
            raise ValueError("Source markup changed: missing product price")
        rows.append(
            item(
                title.get_text(" ", strip=True),
                urljoin(url, link["href"]),
                category,
                number(match[1]),
                text,
            )
        )
    if not rows:
        raise ValueError("Empty product catalogue; refusing a silent partial refresh")
    return rows


def main():
    rows = []
    soup = page("https://solarpanelprices.pk/")
    for table in soup.find_all("table"):
        if "Price Per Watt" not in table.get_text():
            continue
        for tr in table.select("tbody tr"):
            cells = [td.get_text(" ", strip=True) for td in tr.find_all("td")]
            if len(cells) < 4:
                continue
            rate = number(cells[1])
            if not rate:
                continue
            row = item(
                cells[0],
                "https://solarpanelprices.pk/",
                "panel",
                number(cells[2]),
                rate=rate,
            )
            if "in stock" not in cells[3].lower():
                row.update(eligible=False, exclusion_reason=cells[3])
            rows.append(row)
    urls = []
    for route, category in (
        ("solar-inverter", "inverter"),
        ("solar-batteries", "battery"),
    ):
        base = f"https://solarpanelprices.pk/product-category/{route}/"
        first = page(base)
        count = max(
            [
                1,
                *[
                    int(m[1])
                    for a in first.find_all("a", href=True)
                    if (m := re.search(r"/page/(\d+)/", a["href"]))
                ],
            ]
        )
        urls.extend(
            (base if n == 1 else f"{base}page/{n}/", category)
            for n in range(1, count + 1)
        )
    with ThreadPoolExecutor(max_workers=3) as pool:
        for found in pool.map(lambda pair: wordpress(*pair), urls):
            rows.extend(found)
    for category, route in (
        ("panel", "solar-panels"),
        ("inverter", "inverters"),
        ("battery", "batteries"),
    ):
        rows.extend(solarprice(category, route))
    unique = {row["id"]: row for row in rows}
    products = sorted(
        unique.values(), key=lambda row: (row["kind"], row["name"], row["id"])
    )
    if any(
        not any(p["eligible"] and p["kind"] == kind for p in products)
        for kind in ("panel", "pv_inverter", "hybrid", "battery")
    ):
        raise ValueError("Snapshot is missing an equipment category")
    print(
        json.dumps(
            {
                "schema": 1,
                "observed_at": datetime.now(UTC).isoformat(),
                "products": products,
            },
            ensure_ascii=True,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
