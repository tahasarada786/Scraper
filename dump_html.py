from crawler import DocumentationCrawler
from playwright.sync_api import sync_playwright

crawler = DocumentationCrawler()

with sync_playwright() as p:
    browser = p.chromium.launch(headless=False)
    page = browser.new_page()

    html = crawler._get_page_html(
        page,
        "https://gamesbyhyper.com/docs/construction-and-survival-mechanics/farming-system/"
    )

    with open("page.html", "w", encoding="utf-8") as f:
        f.write(html)

    browser.close()

print("Saved page.html")