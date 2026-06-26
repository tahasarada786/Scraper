from crawler import DocumentationCrawler

c = DocumentationCrawler()

docs = c.discover_documents(
    "https://gamesbyhyper.com/docs/"
)

print(len(docs))
print(docs[:10])