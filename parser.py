
from __future__ import annotations

from bs4 import BeautifulSoup, NavigableString, Tag
from urllib.parse import urljoin


class DocumentationParser:
    """
    Parses a GamesByHyper documentation page into a structured document.
    """

    def parse(self, html: str, page_url: str = "") -> dict:
        soup = BeautifulSoup(html, "html.parser")

        article = (
            soup.select_one("article.gbh-docs-article")
            or soup.select_one("main.gbh-docs-main")
            or soup.find("article")
            or soup.find("main")
            or soup.body
        )

        title = self._extract_title(article, soup)

        elements = []

        for node in article.descendants:
            if not isinstance(node, Tag):
                continue

            name = node.name.lower()

            if name in {"script", "style", "nav", "aside", "footer"}:
                continue

            if name in {"h1", "h2", "h3", "h4", "h5", "h6"}:
                text = self._clean(node.get_text(" ", strip=True))
                if text:
                    elements.append({
                        "type": "heading",
                        "level": int(name[1]),
                        "text": text,
                    })

            elif name == "p":
                text = self._clean(node.get_text(" ", strip=True))
                if text:
                    elements.append({
                        "type": "paragraph",
                        "text": text,
                    })

            elif name in {"ul", "ol"}:
                items = [
                    self._clean(li.get_text(" ", strip=True))
                    for li in node.find_all("li", recursive=False)
                ]
                items = [i for i in items if i]
                if items:
                    elements.append({
                        "type": "list",
                        "ordered": name == "ol",
                        "items": items,
                    })

            elif name == "img":
                src = node.get("src")
                if not src:
                    continue

                if "uploads/docs" not in src:
                    continue

                elements.append({
                    "type": "image",
                    "src": urljoin(page_url, src),
                    "alt": node.get("alt", "")
                })

            elif name == "pre":
                text = node.get_text("\n", strip=True)
                if text:
                    elements.append({
                        "type": "code",
                        "text": text,
                    })

            elif name == "table":
                rows = []
                for tr in node.find_all("tr"):
                    row = [
                        self._clean(td.get_text(" ", strip=True))
                        for td in tr.find_all(["td", "th"])
                    ]
                    if row:
                        rows.append(row)

                if rows:
                    elements.append({
                        "type": "table",
                        "rows": rows,
                    })

            elif name == "iframe":
                src = node.get("src", "")
                if "youtube" in src or "youtu.be" in src:
                    elements.append({
                        "type": "video",
                        "src": src,
                    })

        elements = self._deduplicate(elements)

        return {
            "title": title,
            "url": page_url,
            "elements": elements,
        }

    def _extract_title(self, article: Tag, soup: BeautifulSoup) -> str:
        h1 = article.find("h1") if article else None
        if h1:
            return self._clean(h1.get_text(" ", strip=True))

        if soup.title:
            text = soup.title.get_text(strip=True)
            return text.replace("Documentation | Games by Hyper", "").strip()

        return "Untitled"

    def _clean(self, text: str) -> str:
        return " ".join(text.split())

    def _deduplicate(self, elements: list) -> list:
        seen = set()
        output = []

        for e in elements:
            key = (
                e.get("type"),
                e.get("text"),
                e.get("src"),
            )
            if key in seen:
                continue
            seen.add(key)
            output.append(e)

        return output


if __name__ == "__main__":
    import json
    from crawler import DocumentationCrawler

    crawler = DocumentationCrawler()

    pages = crawler.crawl_document(
        "https://gamesbyhyper.com/docs/construction-and-survival-mechanics/farming-system/"
    )

    parser = DocumentationParser()

    result = parser.parse(
        pages[0]["html"],
        pages[0]["url"],
    )

    print(json.dumps(result, indent=2)[:4000])
