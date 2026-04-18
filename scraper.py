"""
scraper.py — Core scraping logic for WebScraper Pro
"""

import asyncio
import logging
from typing import List, Optional, Tuple
from urllib.parse import urljoin

import httpx
from bs4 import BeautifulSoup, Tag

from models import FieldDefinition, ScrapeRequest
from utils import (
    get_logger,
    build_page_url,
    resolve_url,
    make_row_key,
    is_row_empty,
    clean_text,
    extract_rating_from_classes,
)

logger = get_logger(__name__)

# Real Chrome headers — no gzip to avoid binary response issues
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
    "Connection": "keep-alive",
    "Upgrade-Insecure-Requests": "1",
}


def extract_value(element: Tag, field_type: str, trim: bool = True) -> str:
    raw = ""
    if field_type == "text":
        raw = element.get_text(separator=" ", strip=True)
    elif field_type == "href":
        href = element.get("href")
        if not href:
            a = element.find("a")
            href = a.get("href", "") if a else ""
        raw = href or ""
    elif field_type == "src":
        src = element.get("src")
        if not src:
            img = element.find("img")
            src = img.get("src", "") if img else ""
        raw = src or ""
    elif field_type.startswith("attr:"):
        attr_name = field_type.split(":", 1)[1].strip()
        raw = element.get(attr_name, "")
    elif field_type == "attr":
        classes = element.get("class", [])
        raw = extract_rating_from_classes(classes)
    else:
        raw = element.get_text(separator=" ", strip=True)
    value = clean_text(str(raw)) if trim else str(raw)
    return value


def extract_rows_from_page(
    html: str,
    fields: List[FieldDefinition],
    container_selector: Optional[str],
    trim: bool,
) -> Tuple[List[dict], List[str]]:
    soup = BeautifulSoup(html, "html.parser")
    rows: List[dict] = []
    warnings: List[str] = []

    if not fields:
        return rows, warnings

    if container_selector and container_selector.strip():
        containers = soup.select(container_selector.strip())
        logger.info(f"Container '{container_selector}' matched {len(containers)} elements")

        if not containers:
            warnings.append(f"Container selector '{container_selector}' matched 0 elements.")
        else:
            for container in containers:
                row = {}
                for field in fields:
                    try:
                        el = container.select_one(field.selector)
                        row[field.name] = extract_value(el, field.type, trim) if el else ""
                    except Exception as exc:
                        logger.warning(f"Error extracting '{field.name}': {exc}")
                        row[field.name] = ""
                rows.append(row)
            return rows, warnings

    # Fallback — global index-based extraction
    primary = fields[0]
    primary_elements = soup.select(primary.selector)
    logger.info(f"Primary selector '{primary.selector}' matched {len(primary_elements)} elements")

    if not primary_elements:
        warnings.append(f"Selector '{primary.selector}' matched 0 elements.")
        return rows, warnings

    field_elements = {field.name: soup.select(field.selector) for field in fields}

    for i in range(len(primary_elements)):
        row = {}
        for field in fields:
            els = field_elements[field.name]
            row[field.name] = extract_value(els[i], field.type, trim) if i < len(els) else ""
        rows.append(row)

    return rows, warnings


def detect_next_page_url(html: str, current_url: str, next_selector: str) -> Optional[str]:
    soup = BeautifulSoup(html, "html.parser")
    el = soup.select_one(next_selector)
    if not el:
        return None
    href = el.get("href")
    if not href:
        a = el.find("a")
        href = a.get("href") if a else None
    if not href:
        return None
    return resolve_url(current_url, href)


async def fetch_page(url: str, retries: int = 2, timeout: float = 30.0) -> Tuple[Optional[str], Optional[str]]:
    """
    Fetch a URL using a fresh httpx client each time.
    No Accept-Encoding = no gzip = clean readable HTML every time.
    """
    last_error = ""
    attempts = retries + 1

    for attempt in range(1, attempts + 1):
        try:
            logger.info(f"Fetching {url} (attempt {attempt}/{attempts})")
            # Create fresh client each time — avoids connection reuse issues
            async with httpx.AsyncClient(
                headers=HEADERS,
                follow_redirects=True,
                timeout=timeout,
            ) as client:
                resp = await client.get(url)
                if 400 <= resp.status_code < 500:
                    return None, f"HTTP {resp.status_code} — {url}"
                resp.raise_for_status()
                html = resp.text
                logger.info(f"OK {resp.status_code} — {len(html)} chars — product_pod:{('product_pod' in html)}")
                return html, None

        except httpx.TimeoutException:
            last_error = f"Timeout fetching {url}"
            logger.warning(f"{last_error} (attempt {attempt})")
        except httpx.HTTPStatusError as e:
            last_error = f"HTTP {e.response.status_code} — {url}"
            logger.warning(f"{last_error} (attempt {attempt})")
        except httpx.RequestError as e:
            last_error = f"Network error — {type(e).__name__}: {e}"
            logger.warning(f"{last_error} (attempt {attempt})")
        except Exception as e:
            last_error = f"Unexpected error — {e}"
            logger.error(f"{last_error} (attempt {attempt})")

        if attempt < attempts:
            wait = 2 ** (attempt - 1)
            logger.info(f"Retrying in {wait}s…")
            await asyncio.sleep(wait)

    return None, last_error


# Keep this for compatibility with main.py imports
async def fetch_with_retry(client, url, headers, retries=2, timeout=30.0):
    return await fetch_page(url, retries, timeout)


def build_headers(user_agent=None, custom_headers=None):
    return HEADERS.copy()


async def run_scrape(req: ScrapeRequest) -> dict:
    import time
    start_time = time.time()
    all_rows: List[dict] = []
    errors: List[str] = []
    all_warnings: List[str] = []
    seen: set = set()
    duplicates_removed = 0
    pages_attempted = 0
    pages_scraped = 0

    mode = req.pagination_mode
    if mode == "auto":
        mode = "next_button" if req.next_button_selector else "pattern"

    logger.info(f"Scrape start | url={req.url} | mode={mode} | container={req.container_selector} | max_pages={req.max_pages}")

    if mode == "pattern":
        for page_num in range(1, req.max_pages + 1):
            page_url = build_page_url(
                req.url,
                req.pagination_pattern or "catalogue/page-{n}.html",
                page_num,
            )
            pages_attempted += 1
            html, error = await fetch_page(page_url, req.retries)

            if error:
                errors.append(f"Page {page_num}: {error}")
                break

            rows, warnings = extract_rows_from_page(html, req.fields, req.container_selector, req.trim)
            all_warnings.extend(warnings)
            logger.info(f"Page {page_num}: {len(rows)} rows extracted")

            if not rows and page_num > 1:
                break

            duplicates_removed = _add_rows(rows, all_rows, seen, req, duplicates_removed)
            pages_scraped += 1

            if page_num < req.max_pages:
                await asyncio.sleep(req.delay_ms / 1000)

    elif mode == "next_button":
        current_url = req.url
        page_num = 0

        while current_url and page_num < req.max_pages:
            page_num += 1
            pages_attempted += 1
            html, error = await fetch_page(current_url, req.retries)

            if error:
                errors.append(f"Page {page_num}: {error}")
                break

            rows, warnings = extract_rows_from_page(html, req.fields, req.container_selector, req.trim)
            all_warnings.extend(warnings)
            logger.info(f"Page {page_num}: {len(rows)} rows")

            if not rows:
                break

            duplicates_removed = _add_rows(rows, all_rows, seen, req, duplicates_removed)
            pages_scraped += 1

            next_url = detect_next_page_url(html, current_url, req.next_button_selector or "li.next a")
            current_url = next_url

            if current_url and page_num < req.max_pages:
                await asyncio.sleep(req.delay_ms / 1000)

    duration = round(time.time() - start_time, 2)
    success_rate = round((pages_scraped / pages_attempted * 100) if pages_attempted else 0, 1)

    logger.info(f"Done | records={len(all_rows)} | pages={pages_scraped}/{pages_attempted} | {duration}s")

    return {
        "records": all_rows,
        "pages_scraped": pages_scraped,
        "pages_attempted": pages_attempted,
        "total_records": len(all_rows),
        "duplicates_removed": duplicates_removed,
        "success_rate": success_rate,
        "duration_seconds": duration,
        "errors": errors,
        "warnings": all_warnings,
    }


def _add_rows(new_rows, existing_rows, seen, req, current_dups):
    dups = current_dups
    for row in new_rows:
        if req.skip_empty and is_row_empty(row):
            continue
        if req.dedup:
            key = make_row_key(row)
            if key in seen:
                dups += 1
                continue
            seen.add(key)
        existing_rows.append(row)
    return dups
