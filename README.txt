WebScraper Pro v2.0 — Production-Grade Setup
=============================================

FILES
-----
  main.py         → FastAPI app, routes, startup/shutdown
  scraper.py      → Core scraping logic (container-based extraction, retry, pagination)
  models.py       → Pydantic request/response models
  utils.py        → Helpers: logging, URL building, header building
  requirements.txt
  index.html      → GUI frontend

SETUP (one time)
----------------
  pip install -r requirements.txt

RUN
---
  python -m uvicorn main:app --reload --port 8000

API DOCS
--------
  http://localhost:8000/docs          ← Swagger UI (try all endpoints)
  http://localhost:8000/redoc         ← ReDoc UI

ENDPOINTS
---------
  GET  /                              Status check
  GET  /health                        Health probe
  POST /scrape                        Full multi-page scrape
  POST /preview                       Single-page test scrape
  GET  /fetch-html?url=...            Fetch raw HTML (for schema builder)
  GET  /validate-selector?url=&selector=   Test a CSS selector live

NEW IN v2.0
-----------
  ✅ Container-based extraction (no index matching)
  ✅ Next-button pagination (follows "Next ›" links)
  ✅ Retry with exponential backoff (2–3 retries)
  ✅ Python logging (all activity logged to terminal)
  ✅ pages_attempted + success_rate in response
  ✅ Custom headers and cookies support
  ✅ /validate-selector endpoint
  ✅ Split into main.py / scraper.py / models.py / utils.py

BOOKS.TOSCRAPE.COM CONFIG (tested)
-----------------------------------
  URL               : https://books.toscrape.com
  Container         : article.product_pod
  Pagination mode   : next_button
  Next selector     : li.next a
  Fields:
    name    → h3 a          → text
    price   → .price_color  → text
    rating  → .star-rating  → attr
