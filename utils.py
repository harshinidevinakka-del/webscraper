"""
utils.py — Helper functions for WebScraper Pro
"""

import logging
import re
from urllib.parse import urljoin, urlparse
from typing import Optional


def get_logger(name: str = "webscraper") -> logging.Logger:
    logger = logging.getLogger(name)
    if not logger.handlers:
        handler = logging.StreamHandler()
        formatter = logging.Formatter(
            fmt="%(asctime)s  [%(levelname)-8s]  %(name)s — %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )
        handler.setFormatter(formatter)
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)
    return logger


def build_page_url(base_url: str, pattern: str, page: int) -> str:
    if page == 1:
        return base_url
    if "{n}" in pattern:
        suffix = pattern.replace("{n}", str(page))
    else:
        suffix = pattern + str(page)
    if "?" in base_url and suffix.startswith("?"):
        return base_url + "&" + suffix[1:]
    if suffix.startswith("http"):
        return suffix
    return base_url.rstrip("/") + "/" + suffix.lstrip("/")


def resolve_url(base_url: str, href: str) -> str:
    return urljoin(base_url, href)


def is_same_domain(url1: str, url2: str) -> bool:
    return urlparse(url1).netloc == urlparse(url2).netloc


def make_row_key(row: dict) -> str:
    return str(sorted(row.items()))


def is_row_empty(row: dict) -> bool:
    return all(not str(v).strip() for v in row.values())


def clean_text(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


RATING_WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5}


def extract_rating_from_classes(classes: list) -> str:
    for cls in classes:
        if cls.lower() in RATING_WORDS:
            return cls
    if len(classes) >= 2:
        return classes[1]
    return " ".join(classes)


def build_headers(user_agent: str = None, custom_headers: Optional[dict] = None) -> dict:
    """
    Build browser headers WITHOUT Accept-Encoding to avoid gzip/compressed
    responses that BeautifulSoup cannot parse as plain text.
    """
    base = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9",
        # NO Accept-Encoding — prevents gzip compressed responses
        # that arrive as garbled binary and break HTML parsing
        "Connection": "keep-alive",
        "Upgrade-Insecure-Requests": "1",
    }
    if custom_headers:
        base.update(custom_headers)
    return base
