"""
main.py — FastAPI application for WebScraper Pro v2
Run: python -m uvicorn main:app --reload --port 8000
"""

import time
from typing import Optional

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware

from models import ScrapeRequest, ScrapeResponse
from scraper import run_scrape, fetch_with_retry, build_headers
from utils import get_logger

import httpx

logger = get_logger(__name__)

app = FastAPI(
    title="WebScraper Pro API",
    version="2.0.0",
    description="Production-grade web scraping API.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
async def on_startup():
    logger.info("WebScraper Pro API v2.0.0 started.")


@app.on_event("shutdown")
async def on_shutdown():
    logger.info("WebScraper Pro API shutting down.")


@app.get("/", tags=["Info"])
async def root():
    return {"status": "WebScraper Pro API running", "version": "2.0.0", "docs": "/docs"}


@app.get("/health", tags=["Info"])
async def health():
    return {"status": "ok", "timestamp": time.time()}


@app.post("/scrape", response_model=ScrapeResponse, tags=["Scraping"])
async def scrape(req: ScrapeRequest):
    logger.info(f"POST /scrape | url={req.url} | max_pages={req.max_pages}")
    try:
        result = await run_scrape(req)
        return ScrapeResponse(**result)
    except Exception as exc:
        logger.error(f"Error in /scrape: {exc}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(exc))


@app.post("/preview", response_model=ScrapeResponse, tags=["Scraping"])
async def preview(req: ScrapeRequest):
    logger.info(f"POST /preview | url={req.url}")
    req.max_pages = 1
    try:
        result = await run_scrape(req)
        return ScrapeResponse(**result)
    except Exception as exc:
        logger.error(f"Error in /preview: {exc}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(exc))


@app.get("/fetch-html", tags=["Utilities"])
async def fetch_html(
    url: str = Query(..., description="Target URL to fetch"),
    user_agent: str = Query(default="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"),
):
    if not url.startswith(("http://", "https://")):
        raise HTTPException(status_code=400, detail="URL must start with http:// or https://")

    logger.info(f"GET /fetch-html | url={url}")

    # Use httpx with no compression to avoid gzip binary responses
    async with httpx.AsyncClient() as client:
        try:
            resp = await client.get(
                url,
                headers={
                    "User-Agent": user_agent,
                    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                    "Accept-Language": "en-US,en;q=0.9",
                    # No Accept-Encoding — prevents gzip compressed response
                },
                follow_redirects=True,
                timeout=20,
            )
            resp.raise_for_status()
            html = resp.text  # httpx auto-decodes text
        except Exception as e:
            raise HTTPException(status_code=502, detail=f"Failed to fetch: {str(e)}")

    return {
        "url": str(resp.url),
        "html": html[:10000],
        "total_length": len(html),
        "truncated": len(html) > 10000,
        "has_product_pod": "product_pod" in html,  # debug field
    }


@app.get("/validate-selector", tags=["Utilities"])
async def validate_selector(
    url: str = Query(...),
    selector: str = Query(...),
    user_agent: str = Query(default="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"),
):
    if not url.startswith(("http://", "https://")):
        raise HTTPException(status_code=400, detail="URL must start with http:// or https://")

    async with httpx.AsyncClient() as client:
        try:
            resp = await client.get(
                url,
                headers={
                    "User-Agent": user_agent,
                    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                    "Accept-Language": "en-US,en;q=0.9",
                },
                follow_redirects=True,
                timeout=20,
            )
            resp.raise_for_status()
            html = resp.text
        except Exception as e:
            raise HTTPException(status_code=502, detail=str(e))

    from bs4 import BeautifulSoup
    soup = BeautifulSoup(html, "html.parser")

    try:
        matches = soup.select(selector)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Invalid CSS selector: {exc}")

    samples = [el.get_text(strip=True)[:120] for el in matches[:5]]

    return {
        "selector": selector,
        "match_count": len(matches),
        "samples": samples,
    }
