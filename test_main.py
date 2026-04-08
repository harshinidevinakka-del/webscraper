import unittest
from pathlib import Path

from main import OUTPUT_DIR, build_page_url, extract_value, save_records_to_csv, scrape_page
from bs4 import BeautifulSoup


SAMPLE_HTML = """
<html>
  <body>
    <section class="catalog">
      <article class="product_pod">
        <h3><a href="catalogue/book-1.html" title="Book One">Book One</a></h3>
        <p class="price_color">GBP 51.77</p>
        <p class="star-rating Three"></p>
      </article>
      <article class="product_pod">
        <h3><a href="catalogue/book-2.html" title="Book Two">Book Two</a></h3>
        <p class="price_color">GBP 35.02</p>
        <p class="star-rating Five"></p>
      </article>
    </section>
  </body>
</html>
"""


class WebScraperTests(unittest.TestCase):
    def test_build_page_url_handles_relative_pattern(self):
        url = build_page_url("https://books.toscrape.com", "catalogue/page-{n}.html", 3)
        self.assertEqual(url, "https://books.toscrape.com/catalogue/page-3.html")

    def test_extract_value_supports_generic_attr_and_absolute_links(self):
        soup = BeautifulSoup('<a href="item/1" data-id="42">Item</a>', "html.parser")
        anchor = soup.select_one("a")
        self.assertEqual(extract_value(anchor, "href", "https://example.com/base/"), "https://example.com/base/item/1")
        self.assertEqual(extract_value(anchor, "attr:data-id", "https://example.com/base/"), "42")

    def test_scrape_page_groups_rows_correctly(self):
        fields = [
            {"name": "name", "selector": "article.product_pod h3 a", "type": "text"},
            {"name": "price", "selector": ".price_color", "type": "text"},
            {"name": "rating", "selector": ".star-rating", "type": "attr:class"},
            {"name": "link", "selector": "article.product_pod h3 a", "type": "href"},
        ]
        parsed = scrape_page(
            SAMPLE_HTML,
            "https://books.toscrape.com/",
            [type("Field", (), field)() for field in fields],
            True,
        )
        self.assertEqual(len(parsed), 2)
        self.assertEqual(parsed[0]["name"], "Book One")
        self.assertEqual(parsed[0]["price"], "GBP 51.77")
        self.assertIn("Three", parsed[0]["rating"])
        self.assertEqual(parsed[1]["link"], "https://books.toscrape.com/catalogue/book-2.html")

    def test_save_records_to_csv_creates_file(self):
        path = Path(save_records_to_csv([{"name": "Book One", "price": "GBP 51.77"}]))
        self.assertTrue(path.exists())
        self.assertEqual(path.parent, OUTPUT_DIR)
        path.unlink()


if __name__ == "__main__":
    unittest.main()
