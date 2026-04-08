# WebScraper Pro

WebScraper Pro is a small scraping toolkit with:

- a FastAPI backend for fetching and parsing pages
- a single-file frontend for building selectors, previewing results, and exporting data

## What improved

- safer frontend rendering with DOM APIs instead of injecting scraped HTML
- more reliable row extraction in the backend
- support for generic attributes like `attr:data-id`
- automatic normalization of relative `href` and `src` values
- automatic CSV file generation after every scrape
- clearer warnings, validation, and status messages
- cleaner docs and repo setup for git

## Project files

- `main.py` - FastAPI backend
- `index.html` - frontend UI
- `requirements.txt` - Python dependencies
- `test_main.py` - lightweight backend tests

## Setup

1. Create and activate a virtual environment if you want one.
2. Install dependencies:

```bash
pip install -r requirements.txt
```

3. Start the backend:

```bash
uvicorn main:app --reload --port 8000
```

4. Open `index.html` in a browser.
5. Click `Connect`, then run `Preview` or `Run scrape`.

Each scrape now also saves a CSV automatically into the `output/` folder.

## API endpoints

- `GET /health` - backend status check
- `POST /scrape` - scrape multiple pages
- `POST /preview` - scrape only one page
- `GET /fetch-html` - fetch raw HTML for the schema builder

The scrape response includes the saved CSV path in `csv_file`.

## Recommended practice sites

- `https://books.toscrape.com`
- `https://quotes.toscrape.com`
- `https://webscraper.io/test-sites`

## Run tests

```bash
python -m unittest test_main.py
```

## Notes

- Always check a site's terms, robots rules, and rate limits before scraping.
- Start with `Preview` to validate selectors before running a full scrape.
