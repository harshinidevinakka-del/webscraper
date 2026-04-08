"""
WebScraper Pro - FastAPI backend.
Run: python -m uvicorn main:app --reload --port 8000
"""

from __future__ import annotations

import asyncio
import csv
from pathlib import Path
import time
from typing import List, Optional
from urllib.parse import urljoin

import httpx
from bs4 import BeautifulSoup, Tag
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field as PydanticField

app = FastAPI(title="WebScraper Pro API", version="1.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


class Field(BaseModel):
    name: str
    selector: str
    type: str = "text"


class ScrapeRequest(BaseModel):
    url: str
    fields: List[Field]
    pagination_pattern: Optional[str] = "?page={n}"
    max_pages: int = 5
    delay_ms: int = 1200
    dedup: bool = True
    trim: bool = True
    skip_empty: bool = True
    user_agent: str = "Mozilla/5.0 (compatible; WebScraperPro/1.0)"


class ScrapeResponse(BaseModel):
    records: List[dict]
    pages_scraped: int
    total_records: int
    duplicates_removed: int
    duration_seconds: float
    errors: List[str]
    warnings: List[str] = PydanticField(default_factory=list)
    csv_file: str = ""


OUTPUT_DIR = Path(__file__).resolve().parent / "output"
OUTPUT_DIR.mkdir(exist_ok=True)


def normalize_attr_name(field_type: str) -> Optional[str]:
    if not field_type.startswith("attr"):
        return None
    parts = field_type.split(":", 1)
    return parts[1].strip() if len(parts) == 2 and parts[1].strip() else "class"


def extract_value(element: Tag, field_type: str, page_url: str) -> str:
    if field_type == "text":
        return element.get_text(separator=" ", strip=True)

    if field_type == "html":
        return element.decode_contents().strip()

    if field_type in {"href", "src"}:
        raw_value = element.get(field_type, "") or ""
        return urljoin(page_url, raw_value) if raw_value else ""

    attr_name = normalize_attr_name(field_type)
    if attr_name:
        raw_value = element.get(attr_name, "")
        if isinstance(raw_value, list):
            return " ".join(raw_value)
        return str(raw_value).strip()

    return element.get_text(separator=" ", strip=True)


def find_record_containers(primary_els: List[Tag]) -> List[Tag]:
    if len(primary_els) <= 1:
        return primary_els

    preferred_tags = {"article", "li", "tr", "div", "section"}
    containers: List[Tag] = []

    for primary_el in primary_els:
        candidate = None
        for ancestor in [primary_el, *primary_el.parents]:
            if not isinstance(ancestor, Tag):
                continue
            parent = ancestor.parent
            if not isinstance(parent, Tag):
                continue

            siblings = [child for child in parent.find_all(ancestor.name, recursive=False)]
            if len(siblings) > 1 and ancestor.name in preferred_tags:
                candidate = ancestor
                break

        containers.append(candidate or primary_el)

    unique_ids = {id(container) for container in containers}
    return containers if len(unique_ids) == len(primary_els) else primary_els


def scrape_page(html: str, page_url: str, fields: List[Field], trim: bool) -> List[dict]:
    soup = BeautifulSoup(html, "html.parser")
    rows: List[dict] = []

    if not fields:
        return rows

    primary_selector = fields[0].selector.strip()
    if not primary_selector:
        return rows

    primary_els = [el for el in soup.select(primary_selector) if isinstance(el, Tag)]
    if not primary_els:
        return rows

    containers = find_record_containers(primary_els)

    for index, container in enumerate(containers):
        row = {}
        for field in fields:
            selector = field.selector.strip()
            if not selector:
                row[field.name] = ""
                continue

            try:
                field_el = container.select_one(selector) if isinstance(container, Tag) else None
                if field_el is None and index < len(primary_els) and selector == primary_selector:
                    field_el = primary_els[index]
                if field_el is None:
                    fallback_matches = [el for el in soup.select(selector) if isinstance(el, Tag)]
                    field_el = fallback_matches[index] if index < len(fallback_matches) else None

                if field_el is None:
                    row[field.name] = ""
                    continue

                value = extract_value(field_el, field.type, page_url)
                row[field.name] = value.strip() if trim else value
            except Exception:
                row[field.name] = ""
        rows.append(row)

    return rows


async def fetch_page(client: httpx.AsyncClient, url: str, user_agent: str) -> str:
    headers = {
        "User-Agent": user_agent,
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.5",
    }
    response = await client.get(url, headers=headers, follow_redirects=True, timeout=20)
    response.raise_for_status()
    return response.text


def build_page_url(base_url: str, pattern: str, page: int) -> str:
    if page == 1:
        return base_url

    suffix = pattern.replace("{n}", str(page)) if "{n}" in pattern else f"{pattern}{page}"
    if suffix.startswith("?"):
        joiner = "&" if "?" in base_url else ""
        return f"{base_url}{joiner}{suffix[1:]}" if joiner else f"{base_url}{suffix}"
    return urljoin(base_url.rstrip("/") + "/", suffix)


def validate_request(req: ScrapeRequest) -> List[str]:
    warnings = []
    cleaned_fields = [field for field in req.fields if field.name.strip() and field.selector.strip()]
    req.fields = cleaned_fields

    if not req.url.startswith(("http://", "https://")):
        raise HTTPException(status_code=400, detail="URL must start with http:// or https://")
    if not req.fields:
        raise HTTPException(status_code=400, detail="At least one valid field is required")
    if req.max_pages < 1 or req.max_pages > 50:
        raise HTTPException(status_code=400, detail="max_pages must be between 1 and 50")
    if req.delay_ms < 0 or req.delay_ms > 30000:
        raise HTTPException(status_code=400, detail="delay_ms must be between 0 and 30000")

    duplicate_names = {field.name for field in req.fields if sum(1 for item in req.fields if item.name == field.name) > 1}
    if duplicate_names:
        warnings.append("Duplicate field names detected. Later columns may overwrite earlier ones.")

    return warnings


def save_records_to_csv(records: List[dict]) -> str:
    timestamp = time.strftime("%Y%m%d_%H%M%S")
    csv_path = OUTPUT_DIR / f"scraped_data_{timestamp}.csv"

    if not records:
        csv_path.write_text("No records found\n", encoding="utf-8")
        return str(csv_path)

    fieldnames = list(records[0].keys())
    with csv_path.open("w", newline="", encoding="utf-8") as csv_file:
        writer = csv.DictWriter(csv_file, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(records)

    return str(csv_path)


@app.get("/")
async def root():
    return {"status": "WebScraper Pro API running", "docs": "/docs", "version": app.version}


@app.get("/health")
async def health():
    return {"status": "ok", "timestamp": time.time(), "version": app.version}


@app.post("/scrape", response_model=ScrapeResponse)
async def scrape(req: ScrapeRequest):
    warnings = validate_request(req)

    start = time.time()
    all_rows: List[dict] = []
    errors: List[str] = []
    seen: set = set()
    duplicates_removed = 0
    pages_done = 0

    async with httpx.AsyncClient() as client:
        for page_num in range(1, req.max_pages + 1):
            page_url = build_page_url(req.url, req.pagination_pattern or "?page={n}", page_num)
            try:
                html = await fetch_page(client, page_url, req.user_agent)
                rows = scrape_page(html, page_url, req.fields, req.trim)

                if not rows and page_num > 1:
                    break

                for row in rows:
                    if req.skip_empty and all(not str(value).strip() for value in row.values()):
                        continue

                    key = tuple(sorted((column, str(value)) for column, value in row.items()))
                    if req.dedup and key in seen:
                        duplicates_removed += 1
                        continue

                    seen.add(key)
                    all_rows.append(row)

                pages_done += 1

                if page_num < req.max_pages and req.delay_ms:
                    await asyncio.sleep(req.delay_ms / 1000)

            except httpx.HTTPStatusError as exc:
                errors.append(f"Page {page_num}: HTTP {exc.response.status_code} at {page_url}")
                break
            except httpx.RequestError as exc:
                errors.append(f"Page {page_num}: Request error - {exc}")
                break
            except Exception as exc:
                errors.append(f"Page {page_num}: {exc}")
                break

    duration = round(time.time() - start, 2)
    csv_file = save_records_to_csv(all_rows)
    return ScrapeResponse(
        records=all_rows,
        pages_scraped=pages_done,
        total_records=len(all_rows),
        duplicates_removed=duplicates_removed,
        duration_seconds=duration,
        errors=errors,
        warnings=warnings,
        csv_file=csv_file,
    )


@app.post("/preview", response_model=ScrapeResponse)
async def preview(req: ScrapeRequest):
    req.max_pages = 1
    return await scrape(req)


@app.get("/fetch-html")
async def fetch_html(
    url: str,
    user_agent: str = "Mozilla/5.0 (compatible; WebScraperPro/1.0)",
    max_chars: int = 12000,
):
    if not url.startswith(("http://", "https://")):
        raise HTTPException(status_code=400, detail="URL must start with http:// or https://")
    if max_chars < 1000 or max_chars > 50000:
        raise HTTPException(status_code=400, detail="max_chars must be between 1000 and 50000")

    async with httpx.AsyncClient() as client:
        try:
            html = await fetch_page(client, url, user_agent)
            return {"html": html[:max_chars], "length": len(html)}
        except httpx.HTTPStatusError as exc:
            raise HTTPException(status_code=exc.response.status_code, detail=str(exc)) from exc
        except Exception as exc:
            raise HTTPException(status_code=500, detail=str(exc)) from exc
