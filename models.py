"""
models.py — Pydantic request/response models for WebScraper Pro
"""

from pydantic import BaseModel, HttpUrl, Field, field_validator
from typing import List, Optional, Dict


class FieldDefinition(BaseModel):
    """
    Defines a single data field to extract from each page.

    Attributes:
        name        : Column name in the output (e.g. "price")
        selector    : CSS selector to locate the element (e.g. ".price_color")
        type        : Extraction strategy — text | href | src | attr | attr:<name>
        container   : Optional CSS selector for the parent card/container.
                      When set, this field is extracted WITHIN that container
                      instead of globally on the page.
    """
    name: str
    selector: str
    type: str = "text"
    container: Optional[str] = None  # e.g. "article.product_pod"

    @field_validator("type")
    @classmethod
    def validate_type(cls, v: str) -> str:
        allowed_prefixes = ("text", "href", "src", "attr")
        if not any(v == p or v.startswith(f"{p}:") for p in allowed_prefixes):
            raise ValueError(
                f"Invalid type '{v}'. Must be one of: text, href, src, attr, attr:<attribute_name>"
            )
        return v


class ScrapeRequest(BaseModel):
    """
    Full configuration object sent by the client to trigger a scrape.
    """
    url: str                                            # Target URL to scrape
    fields: List[FieldDefinition]                       # Fields to extract
    container_selector: Optional[str] = None           # Global parent container (e.g. "article.product_pod")
    pagination_pattern: Optional[str] = "?page={n}"   # Pattern for page-number pagination
    next_button_selector: Optional[str] = "li.next a" # CSS selector for "Next" button link
    pagination_mode: str = "pattern"                   # "pattern" | "next_button" | "auto"
    max_pages: int = Field(default=5, ge=1, le=100)
    delay_ms: int = Field(default=1200, ge=0, le=30000)
    retries: int = Field(default=2, ge=0, le=5)        # Retry count per failed request
    dedup: bool = True                                  # Remove duplicate rows
    trim: bool = True                                   # Strip whitespace from values
    skip_empty: bool = True                             # Skip rows where all fields are empty
    user_agent: str = "Mozilla/5.0 (compatible; WebScraperPro/1.0)"
    custom_headers: Optional[Dict[str, str]] = None    # Extra HTTP headers
    cookies: Optional[Dict[str, str]] = None           # Session cookies

    @field_validator("url")
    @classmethod
    def validate_url(cls, v: str) -> str:
        if not v.startswith(("http://", "https://")):
            raise ValueError("URL must start with http:// or https://")
        return v

    @field_validator("pagination_mode")
    @classmethod
    def validate_pagination_mode(cls, v: str) -> str:
        if v not in ("pattern", "next_button", "auto"):
            raise ValueError("pagination_mode must be 'pattern', 'next_button', or 'auto'")
        return v


class ScrapeResponse(BaseModel):
    """
    Structured response returned after a scrape job completes.
    """
    records: List[dict]              # Extracted data rows
    pages_scraped: int               # Pages that returned data successfully
    pages_attempted: int             # Total pages attempted (including failed)
    total_records: int               # Final count after dedup/filtering
    duplicates_removed: int
    success_rate: float              # pages_scraped / pages_attempted * 100
    duration_seconds: float
    errors: List[str]                # Per-page error messages
    warnings: List[str]             # Non-fatal warnings (e.g. missing fields)
