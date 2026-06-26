from __future__ import annotations

import time
from urllib.parse import urljoin

from bs4 import BeautifulSoup
from playwright.sync_api import sync_playwright


class DocumentationCrawler:

    def __init__(self):
        self.timeout = 30000
        self.max_pages = 100

    def _log(self, callback, message):
        if callback:
            callback(message)

    def _progress(self, callback, value, message=None):
        if callback:
            callback(value, message)

    def _get_page_html(self, page, url):

        page.goto(
            url,
            wait_until="domcontentloaded",
            timeout=60000
        )

        page.wait_for_load_state("load")
        page.wait_for_timeout(3000)

        return page.content()

    def discover_documents(
        self,
        root_url,
        log_callback=None,
        progress_callback=None,
    ):

        docs = []
        seen = set()

        self._log(log_callback, f"Opening {root_url}")

        with sync_playwright() as p:

            browser = p.chromium.launch(headless=True)

            page = browser.new_page()

            html = self._get_page_html(page, root_url)

            soup = BeautifulSoup(html, "html.parser")

            links = soup.find_all("a")

            total = max(len(links), 1)

            setup_keywords = [
                "getting started",
                "start here",
                "configure",
                "customize",
                "change ",
                "determine ",
                "add your",
                "integration",
                "setup",
                "set up",
                "migration",
                "install",
            ]

            reference_keywords = [
                "faq",
                "folder structure",
                "gameplay tags",
                "datamanagement",
                "documentation",
                "support",
                "troubleshooting",
                "system atlas",
            ]

            for index, link in enumerate(links):

                href = link.get("href")

                if not href:
                    continue

                absolute_url = urljoin(root_url, href)

                if "/docs/" not in absolute_url:
                    continue

                if absolute_url in seen:
                    continue

                title = link.get_text(" ", strip=True)

                if not title:
                    continue

                title_lower = title.lower()

                doc_type = "system"

                if any(k in title_lower for k in setup_keywords):
                    doc_type = "setup"

                elif any(k in title_lower for k in reference_keywords):
                    doc_type = "reference"

                seen.add(absolute_url)

                docs.append(
                    {
                        "title": title,
                        "url": absolute_url,
                        "type": doc_type,
                    }
                )

                self._progress(
                    progress_callback,
                    int((index / total) * 100),
                    f"Found: {title}"
                )

            browser.close()

        docs.sort(
            key=lambda x: (
                x["type"],
                x["title"].lower()
            )
        )

        systems = sum(
            1 for d in docs
            if d["type"] == "system"
        )

        setups = sum(
            1 for d in docs
            if d["type"] == "setup"
        )

        references = sum(
            1 for d in docs
            if d["type"] == "reference"
        )

        self._log(
            log_callback,
            f"Systems: {systems} | Setup: {setups} | Reference: {references}"
        )

        self._log(
            log_callback,
            f"Documentation entries discovered: {len(docs)}"
        )

        return docs

    def crawl_document(
        self,
        url,
        include_child_pages=True,
        log_callback=None,
        progress_callback=None,
    ):

        pages = []

        self._log(log_callback, f"Opening {url}")

        with sync_playwright() as p:

            browser = p.chromium.launch(headless=True)

            page = browser.new_page()

            try:

                html = self._get_page_html(page, url)

                pages.append(
                    {
                        "url": url,
                        "html": html,
                    }
                )

                self._progress(
                    progress_callback,
                    100,
                    "Page downloaded"
                )

                self._log(
                    log_callback,
                    "Download complete."
                )

            except Exception as e:

                self._log(
                    log_callback,
                    f"Failed to download page:\n{e}"
                )

            browser.close()

        return pages

    def crawl(
        self,
        url,
        recursive=True,
        include_child_pages=True,
        log_callback=None,
        progress_callback=None,
    ):
        return self.crawl_document(
            url=url,
            include_child_pages=include_child_pages,
            log_callback=log_callback,
            progress_callback=progress_callback,
        )