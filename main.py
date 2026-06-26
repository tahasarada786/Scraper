"""
main.py

GUI and orchestration layer for the documentation-to-PDF exporter.

Expected companion modules:

crawler.py
    - DocumentationCrawler class
    - Methods that discover docs and/or crawl pages

parser.py
    - Functions or class methods that extract structured blocks
    - Keeps text/images/tables/code blocks/audio/video references as-is

pdf_generator.py
    - Functions or class methods that write one PDF per document

This file is intentionally flexible about the exact function names in those
modules, so you can keep the implementation clean without forcing one rigid API.
"""

from __future__ import annotations

import inspect
import os
import queue
import threading
import traceback
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from tkinter import (
    Tk,
    StringVar,
    BooleanVar,
    END,
    NSEW,
    EW,
    LEFT,
    RIGHT,
    Y,
    X,
    BOTH,
    BOTTOM,
    TOP,
    W,
    E,
    S,
    N,
)
from tkinter import filedialog, messagebox
import tkinter as tk
from tkinter import ttk


DEFAULT_ROOT_URL = "https://gamesbyhyper.com/docs/"
APP_TITLE = "Hyper Docs Exporter"


@dataclass
class DocumentItem:
    title: str
    url: str
    selected: BooleanVar


class ScrollableFrame(ttk.Frame):
    def __init__(self, parent, *args, **kwargs):
        super().__init__(parent, *args, **kwargs)

        self.canvas = tk.Canvas(self, highlightthickness=0)
        self.scrollbar = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.inner = ttk.Frame(self.canvas)

        self.inner.bind(
            "<Configure>",
            lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all"))
        )

        self._window = self.canvas.create_window((0, 0), window=self.inner, anchor="nw")
        self.canvas.configure(yscrollcommand=self.scrollbar.set)

        self.canvas.bind(
            "<Configure>",
            self._on_canvas_configure
        )

        self.canvas.pack(side=LEFT, fill=BOTH, expand=True)
        self.scrollbar.pack(side=RIGHT, fill=Y)

    def _on_canvas_configure(self, event):
        self.canvas.itemconfigure(self._window, width=event.width)


class App:
    def __init__(self, root: Tk):
        self.root = root
        self.root.title(APP_TITLE)
        self.root.geometry("1220x760")
        self.root.minsize(1060, 650)

        self.root_url_var = StringVar(value=DEFAULT_ROOT_URL)
        self.output_dir_var = StringVar(value=str(Path.cwd() / "output"))
        self.status_var = StringVar(value="Ready")
        self.progress_var = tk.IntVar(value=0)

        self.ui_queue: queue.Queue = queue.Queue()
        self.documents: list[DocumentItem] = []
        self._busy = False

        self._build_ui()
        self.root.after(100, self._process_ui_queue)

    # ----------------------------
    # UI
    # ----------------------------
    def _build_ui(self):
        self.root.columnconfigure(0, weight=1)
        self.root.rowconfigure(1, weight=1)

        top = ttk.Frame(self.root, padding=10)
        top.grid(row=0, column=0, sticky=NSEW)
        top.columnconfigure(1, weight=1)

        docs_root_label = ttk.Label(top, text="Documentation Root URL")
        docs_root_label.grid(row=0, column=0, sticky=W, padx=(0, 8), pady=(0, 6))

        self.root_url_entry = ttk.Entry(top, textvariable=self.root_url_var)
        self.root_url_entry.grid(row=0, column=1, sticky=EW, pady=(0, 6))

        self.refresh_button = ttk.Button(top, text="Refresh Docs", command=self.refresh_docs)
        self.refresh_button.grid(row=0, column=2, sticky=E, padx=(8, 0), pady=(0, 6))

        out_label = ttk.Label(top, text="Output Folder")
        out_label.grid(row=1, column=0, sticky=W, padx=(0, 8))

        self.output_entry = ttk.Entry(top, textvariable=self.output_dir_var)
        self.output_entry.grid(row=1, column=1, sticky=EW)

        self.browse_button = ttk.Button(top, text="Browse", command=self.browse_output_folder)
        self.browse_button.grid(row=1, column=2, sticky=E, padx=(8, 0))

        middle = ttk.Frame(self.root, padding=(10, 0, 10, 10))
        middle.grid(row=1, column=0, sticky=NSEW)
        middle.columnconfigure(0, weight=2)
        middle.columnconfigure(1, weight=1)
        middle.rowconfigure(0, weight=1)

        # Left panel: docs
        left = ttk.LabelFrame(middle, text="Available Documentation", padding=8)
        left.grid(row=0, column=0, sticky=NSEW, padx=(0, 6))
        left.columnconfigure(0, weight=1)
        left.rowconfigure(1, weight=1)

        left_buttons = ttk.Frame(left)
        left_buttons.grid(row=0, column=0, sticky=EW, pady=(0, 8))
        left_buttons.columnconfigure((0, 1), weight=1)

        self.select_all_button = ttk.Button(left_buttons, text="Select All", command=self.select_all_docs)
        self.select_all_button.grid(row=0, column=0, sticky=W)

        self.deselect_all_button = ttk.Button(left_buttons, text="Deselect All", command=self.deselect_all_docs)
        self.deselect_all_button.grid(row=0, column=1, sticky=W, padx=(8, 0))

        self.docs_scroll = ScrollableFrame(left)
        self.docs_scroll.grid(row=1, column=0, sticky=NSEW)

        # Right panel: logs
        right = ttk.LabelFrame(middle, text="Live Logs", padding=8)
        right.grid(row=0, column=1, sticky=NSEW, padx=(6, 0))
        right.columnconfigure(0, weight=1)
        right.rowconfigure(0, weight=1)

        log_frame = ttk.Frame(right)
        log_frame.grid(row=0, column=0, sticky=NSEW)
        log_frame.columnconfigure(0, weight=1)
        log_frame.rowconfigure(0, weight=1)

        self.log_text = tk.Text(
            log_frame,
            wrap="word",
            height=20,
            state="disabled",
            font=("Consolas", 10),
        )
        log_scroll = ttk.Scrollbar(log_frame, orient="vertical", command=self.log_text.yview)
        self.log_text.configure(yscrollcommand=log_scroll.set)

        self.log_text.grid(row=0, column=0, sticky=NSEW)
        log_scroll.grid(row=0, column=1, sticky=NSEW)

        bottom = ttk.Frame(self.root, padding=(10, 0, 10, 10))
        bottom.grid(row=2, column=0, sticky=EW)
        bottom.columnconfigure(0, weight=1)

        status_row = ttk.Frame(bottom)
        status_row.grid(row=0, column=0, sticky=EW)
        status_row.columnconfigure(0, weight=1)

        self.status_label = ttk.Label(status_row, textvariable=self.status_var)
        self.status_label.grid(row=0, column=0, sticky=W)

        self.progress = ttk.Progressbar(
            status_row,
            orient="horizontal",
            mode="determinate",
            maximum=100,
            variable=self.progress_var,
        )
        self.progress.grid(row=0, column=1, sticky=EW, padx=(12, 0))

        action_row = ttk.Frame(bottom)
        action_row.grid(row=1, column=0, sticky=EW, pady=(8, 0))
        action_row.columnconfigure(0, weight=1)

        self.generate_button = ttk.Button(action_row, text="Generate PDFs", command=self.generate_pdfs)
        self.generate_button.grid(row=0, column=0, sticky=E)

        # Make Enter refresh, because clicking buttons forever is a lovely ritual but not required.
        self.root.bind("<Return>", lambda event: self.refresh_docs())

        self._append_log("Application started.")
        self._append_log(f"Default root URL: {DEFAULT_ROOT_URL}")
        self._append_log(f"Default output folder: {self.output_dir_var.get()}")

    # ----------------------------
    # Logging / queue handling
    # ----------------------------
    def _timestamp(self) -> str:
        return datetime.now().strftime("%H:%M:%S")

    def _queue_log(self, message: str):
        self.ui_queue.put(("log", str(message)))

    def _queue_status(self, message: str):
        self.ui_queue.put(("status", str(message)))

    def _queue_progress(self, value: int):
        value = max(0, min(100, int(value)))
        self.ui_queue.put(("progress", value))

    def _queue_busy(self, busy: bool):
        self.ui_queue.put(("busy", bool(busy)))

    def _queue_docs(self, docs):
        self.ui_queue.put(("docs", docs))

    def _append_log(self, message: str):
        self.log_text.configure(state="normal")
        self.log_text.insert(END, f"[{self._timestamp()}] {message}\n")
        self.log_text.see(END)
        self.log_text.configure(state="disabled")

    def _process_ui_queue(self):
        try:
            while True:
                action, payload = self.ui_queue.get_nowait()

                if action == "log":
                    self._append_log(payload)

                elif action == "status":
                    self.status_var.set(payload)

                elif action == "progress":
                    self.progress_var.set(payload)

                elif action == "docs":
                    self._populate_docs(payload)

                elif action == "busy":
                    self._set_busy(payload)

        except queue.Empty:
            pass
        finally:
            self.root.after(100, self._process_ui_queue)

    def _set_busy(self, busy: bool):
        self._busy = busy
        state = "disabled" if busy else "normal"
        self.refresh_button.configure(state=state)
        self.generate_button.configure(state=state)
        self.browse_button.configure(state=state)
        self.select_all_button.configure(state=state)
        self.deselect_all_button.configure(state=state)
        self.root_url_entry.configure(state=state)
        self.output_entry.configure(state=state)

    # ----------------------------
    # Utility helpers
    # ----------------------------
    def _normalize_docs_result(self, result):

        normalized = []
        if result is None:
            return normalized

        if isinstance(result, dict):

            for title, url in result.items():

                if title and url:

                    normalized.append(
                        {
                            "title": str(title).strip(),
                            "url": str(url).strip(),
                            "type": "system",
                        }
                    )

            return normalized

        if isinstance(result, list):

            for item in result:

                if isinstance(item, dict):

                    title = (
                        item.get("title")
                        or item.get("name")
                        or item.get("label")
                    )

                    url = (
                        item.get("url")
                        or item.get("href")
                        or item.get("link")
                    )

                    doc_type = item.get(
                        "type",
                        "system"
                    )

                    if title and url:

                        normalized.append(
                            {
                                "title": str(title).strip(),
                                "url": str(url).strip(),
                                "type": doc_type,
                            }
                        )

                elif isinstance(item, tuple) and len(item) >= 2:

                    title, url = item[0], item[1]

                    if title and url:

                        normalized.append(
                            {
                                "title": str(title).strip(),
                                "url": str(url).strip(),
                                "type": "system",
                            }
                        )

                elif isinstance(item, str):

                    normalized.append(
                        {
                            "title": item.strip(),
                            "url": item.strip(),
                            "type": "system",
                        }
                    )

        return normalized
    def _sanitize_filename(self, name: str) -> str:
        name = name.strip().replace("/", "_").replace("\\", "_")
        illegal = '<>:"|?*'
        for ch in illegal:
            name = name.replace(ch, "_")
        name = "_".join(part for part in name.split() if part)
        name = name.strip("._ ")
        return name or "document"

    def _safe_call(self, func, *args, **kwargs):
        """
        Calls a function/method using only the kwargs it actually accepts.
        This keeps the GUI flexible while crawler/parser/pdf modules are evolving.
        """
        try:
            sig = inspect.signature(func)
            filtered_kwargs = {k: v for k, v in kwargs.items() if k in sig.parameters}
            return func(*args, **filtered_kwargs)
        except (TypeError, ValueError):
            # Some builtins / weird callables may not expose signature properly.
            return func(*args, **kwargs)

    def _make_log_callback(self):
        def cb(message):
            self._queue_log(str(message))
        return cb

    def _make_progress_callback(self):
        """
        Flexible progress callback.

        The future modules can call it like:
            progress_callback(35)
            progress_callback(35, "Downloading page 2/7")
            progress_callback(percent=35, message="...")
            progress_callback(message="...")
        """
        def cb(*args, **kwargs):
            percent = None
            message = None

            if args:
                if len(args) == 1:
                    if isinstance(args[0], (int, float)):
                        percent = args[0]
                    else:
                        message = str(args[0])
                else:
                    if isinstance(args[0], (int, float)):
                        percent = args[0]
                    if len(args) > 1:
                        message = str(args[1])

            if "percent" in kwargs:
                percent = kwargs["percent"]
            if "message" in kwargs:
                message = kwargs["message"]

            if message:
                self._queue_log(message)
            if percent is not None:
                try:
                    self._queue_progress(int(percent))
                except Exception:
                    pass

        return cb

    def _collect_selected_docs(self):
        selected = []
        for item in self.documents:
            if item.selected.get():
                selected.append({"title": item.title, "url": item.url})
        return selected

    # ----------------------------
    # UI actions
    # ----------------------------
    def browse_output_folder(self):
        folder = filedialog.askdirectory(title="Choose output folder")
        if folder:
            self.output_dir_var.set(folder)
            self._queue_log(f"Output folder selected: {folder}")

    def select_all_docs(self):
        for item in self.documents:
            item.selected.set(True)

    def deselect_all_docs(self):
        for item in self.documents:
            item.selected.set(False)

    def _clear_docs_ui(self):
        for child in self.docs_scroll.inner.winfo_children():
            child.destroy()
        self.documents.clear()

    def _populate_docs(self, docs):
        self._clear_docs_ui()

        if not docs:
            self._append_log("No documentation entries found.")
            self.status_var.set("No docs found")
            return

        systems = [d for d in docs if d.get("type") == "system"]
        setups = [d for d in docs if d.get("type") == "setup"]
        references = [d for d in docs if d.get("type") == "reference"]

        row_index = 0

        def add_section(section_name, section_docs):
            nonlocal row_index

            if not section_docs:
                return

            section_var = BooleanVar(value=True)
            section_vars = []

            def toggle_section():
                for doc_var in section_vars:
                    doc_var.set(section_var.get())

            header_frame = ttk.Frame(self.docs_scroll.inner)
            header_frame.grid(
                row=row_index,
                column=0,
                sticky=EW,
                pady=(10, 4)
            )
            header_frame.columnconfigure(1, weight=1)

            ttk.Checkbutton(
                header_frame,
                variable=section_var,
                command=toggle_section
            ).grid(
                row=0,
                column=0,
                sticky=W
            )

            ttk.Label(
                header_frame,
                text=f"{section_name} ({len(section_docs)})",
                font=("Segoe UI", 10, "bold")
            ).grid(
                row=0,
                column=1,
                sticky=W
            )

            row_index += 1

            for doc in section_docs:
                title = doc["title"]
                url = doc["url"]

                var = BooleanVar(value=True)
                self.documents.append(
                    DocumentItem(
                        title=title,
                        url=url,
                        selected=var
                    )
                )
                section_vars.append(var)

                row = ttk.Frame(self.docs_scroll.inner)
                row.grid(
                    row=row_index,
                    column=0,
                    sticky=EW,
                    pady=2
                )
                row.columnconfigure(0, weight=1)

                chk = ttk.Checkbutton(
                    row,
                    text=title,
                    variable=var
                )
                chk.grid(
                    row=0,
                    column=0,
                    sticky=W
                )

                row_index += 1

        add_section("Systems", systems)
        add_section("Setup Guides", setups)
        add_section("Reference Docs", references)

        self.status_var.set(f"Loaded {len(self.documents)} documentation entries")
        self._append_log(
            f"Systems: {len(systems)} | "
            f"Setup: {len(setups)} | "
            f"Reference: {len(references)}"
        )

    def refresh_docs(self):
        if self._busy:
            return

        root_url = self.root_url_var.get().strip()

        if not root_url:
            messagebox.showerror(
                "Missing URL",
                "Please enter a documentation root URL."
            )
            return

        self._queue_busy(True)
        self._queue_progress(0)
        self._queue_status("Refreshing documentation list...")
        self._queue_log(
            f"Refreshing documentation list from {root_url}"
        )

        worker = threading.Thread(
            target=self._refresh_docs_worker,
            args=(root_url,),
            daemon=True,
        )

        worker.start()
    def generate_pdfs(self):
        if self._busy:
            return

        selected = self._collect_selected_docs()
        if not selected:
            messagebox.showinfo("Nothing selected", "Select at least one documentation entry first.")
            return

        output_dir = self.output_dir_var.get().strip()
        if not output_dir:
            messagebox.showerror("Missing output folder", "Please choose an output folder.")
            return

        output_path = Path(output_dir)
        output_path.mkdir(parents=True, exist_ok=True)

        self._queue_busy(True)
        self._queue_progress(0)
        self._queue_status("Generating PDFs...")
        self._queue_log(f"Generating PDFs into: {output_path}")

        worker = threading.Thread(
            target=self._generate_pdfs_worker,
            args=(selected, output_path),
            daemon=True,
        )
        worker.start()

    # ----------------------------
    # Workers
    # ----------------------------
    def _refresh_docs_worker(self, root_url: str):
        log_cb = self._make_log_callback()
        progress_cb = self._make_progress_callback()

        try:
            from crawler import DocumentationCrawler

            log_cb("Opening documentation index...")
            crawler = DocumentationCrawler()

            docs_result = None

            # Try likely discovery method names in order.
            for method_name in (
                "discover_documents",
                "discover_docs",
                "fetch_documentation_index",
                "get_documentation_index",
                "list_documents",
            ):
                if hasattr(crawler, method_name):
                    method = getattr(crawler, method_name)
                    docs_result = self._safe_call(
                        method,
                        root_url,
                        log_callback=log_cb,
                        progress_callback=progress_cb,
                    )
                    break

            # Fallback: if the crawler only has crawl(), try that.
            if docs_result is None and hasattr(crawler, "crawl"):
                crawl_method = getattr(crawler, "crawl")
                docs_result = self._safe_call(
                    crawl_method,
                    root_url,
                    recursive=True,
                    log_callback=log_cb,
                    progress_callback=progress_cb,
                )

            docs = self._normalize_docs_result(docs_result)

            if not docs:
                log_cb("No documentation entries returned.")
                self._queue_docs([])
                self._queue_status("No docs found")
            else:
                log_cb(f"Documentation entries discovered: {len(docs)}")
                self._queue_docs(docs)
                self._queue_status(f"Found {len(docs)} documentation entries")
                self._queue_progress(100)

        except Exception as e:
            log_cb(f"Refresh failed: {e}")
            log_cb(traceback.format_exc())
            messagebox.showerror("Refresh failed", str(e))
        finally:
            self._queue_busy(False)

    def _generate_pdfs_worker(self, selected_docs, output_path: Path):
        log_cb = self._make_log_callback()
        progress_cb = self._make_progress_callback()

        total_docs = len(selected_docs)

        try:
            from crawler import DocumentationCrawler
            from parser import DocumentationParser
            from pdf_generator import PDFGenerator

            crawler = DocumentationCrawler()
            parser = DocumentationParser()
            pdf_gen = PDFGenerator()

            for index, doc in enumerate(selected_docs, start=1):
                title = doc["title"]
                url = doc["url"]

                log_cb(f"Starting export: {title}")
                self._queue_status(f"Exporting {title} ({index}/{total_docs})")

                # Crawl the document
                crawled = None
                for method_name in (
                    "crawl_document",
                    "crawl_page",
                    "fetch_document",
                    "fetch_pages",
                    "crawl",
                ):
                    if hasattr(crawler, method_name):
                        method = getattr(crawler, method_name)
                        crawled = self._safe_call(
                            method,
                            url,
                            include_child_pages=True,
                            log_callback=log_cb,
                            progress_callback=progress_cb,
                        )
                        break

                # If the crawler only gives us a single HTML string, normalize it.
                pages = []
                if isinstance(crawled, str):
                    pages = [{"url": url, "html": crawled}]
                elif isinstance(crawled, dict):
                    if "html" in crawled:
                        pages = [crawled]
                    else:
                        pages = [{"url": url, "html": str(crawled)}]
                elif isinstance(crawled, list):
                    pages = crawled
                elif crawled is None:
                    pages = []
                else:
                    pages = [{"url": url, "html": str(crawled)}]

                if not pages:
                    log_cb(f"No pages returned for: {title}")
                    continue

                log_cb(f"Pages collected for {title}: {len(pages)}")

                # Parse pages into blocks
                all_blocks = []
                for page_index, page in enumerate(pages, start=1):
                    page_url = page.get("url", url) if isinstance(page, dict) else url
                    html = page.get("html", "") if isinstance(page, dict) else str(page)

                    log_cb(f"Parsing page {page_index}/{len(pages)}: {page_url}")

                    parsed = None
                    for method_name in (
                        "parse_page",
                        "parse_html",
                        "extract_blocks",
                        "extract_content",
                        "parse_document",
                    ):
                        if hasattr(parser, method_name):
                            method = getattr(parser, method_name)
                            parsed = self._safe_call(
                                method,
                                html,
                                base_url=page_url,
                                log_callback=log_cb,
                            )
                            break

                    if parsed is None:
                        raise RuntimeError("parser.py does not expose a supported parse method")

                    if isinstance(parsed, list):
                        all_blocks.extend(parsed)
                    elif isinstance(parsed, dict) and "blocks" in parsed:
                        all_blocks.extend(parsed["blocks"])
                    else:
                        all_blocks.append(parsed)

                # Generate PDF
                safe_name = self._sanitize_filename(title)
                pdf_file = output_path / f"{safe_name}.pdf"

                log_cb(f"Writing PDF: {pdf_file.name}")

                generated = None
                for method_name in (
                    "generate_pdf",
                    "write_pdf",
                    "build_pdf",
                    "create_pdf",
                ):
                    if hasattr(pdf_gen, method_name):
                        method = getattr(pdf_gen, method_name)
                        generated = self._safe_call(
                            method,
                            title=title,
                            blocks=all_blocks,
                            output_path=str(pdf_file),
                            log_callback=log_cb,
                        )
                        break

                # If the PDF generator returned a path/string, log it.
                if generated:
                    log_cb(f"PDF generator returned: {generated}")

                log_cb(f"PDF saved: {pdf_file}")
                self._queue_progress(int((index / total_docs) * 100))

            self._queue_status("Export complete")
            self._queue_progress(100)
            log_cb("All selected PDFs generated successfully.")
            messagebox.showinfo("Done", "Selected PDFs were generated successfully.")

        except Exception as e:
            log_cb(f"Export failed: {e}")
            log_cb(traceback.format_exc())
            messagebox.showerror("Export failed", str(e))
        finally:
            self._queue_busy(False)


def main():
    root = Tk()
    # A slightly cleaner default ttk look on most systems
    try:
        style = ttk.Style()
        if "vista" in style.theme_names():
            style.theme_use("vista")
        elif "clam" in style.theme_names():
            style.theme_use("clam")
    except Exception:
        pass

    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()