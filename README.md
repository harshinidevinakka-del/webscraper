Production-grade web scraping application built with FastAPI, BeautifulSoup, and a custom HTML GUI frontend. 
 
## Features 
- Container-based CSS selector extraction 
- Next-button and pattern-based pagination 
- Retry logic with exponential backoff 
- Deduplication and whitespace trimming 
- Export as CSV and JSON 
- Live selector validation 
- Python logging throughout 
 
## How to run 
pip install -r requirements.txt 
python -m uvicorn main:app --reload --port 8000 
