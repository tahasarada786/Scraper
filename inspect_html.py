from crawler import DocumentationCrawler

crawler = DocumentationCrawler()

pages = crawler.crawl_document(
    "https://gamesbyhyper.com/docs/construction-and-survival-mechanics/farming-system/"
)

print(len(pages))
print(pages[0]["url"])
print(len(pages[0]["html"]))