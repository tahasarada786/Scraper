from crawler import DocumentationCrawler

c = DocumentationCrawler()

docs = c.discover_documents(
    "https://gamesbyhyper.com/docs/"
)

print("COUNT =", len(docs))