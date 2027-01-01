"""The text of an uploaded document, as markdown.

PDF, plain text, markdown and CSV work as they did in the old API. DOCX and HTML went through
Cloudflare Workers AI there; here they are converted locally, with merged table cells repeated so
that every row can be read alone.
"""

import codecs
import io
import re
import zipfile
from html.parser import HTMLParser

import mammoth
import pypdfium2

from cnr_api.ai.chunking import pages_to_markdown

ALLOWED = ("pdf", "docx", "txt", "md", "csv", "html")
MAX_UNZIPPED = 300 * 1024 * 1024
HEADINGS = ("h1", "h2", "h3", "h4", "h5", "h6")
BLOCKS = frozenset((
    "p", "div", "section", "article", "main", "header", "footer", "aside", "ul", "ol", "dl", "dt",
    "dd", "pre", "blockquote", "figure", "figcaption", "form", "hr", "body", "address", *HEADINGS))
SKIPPED = ("script", "style", "template", "noscript", "title", "svg", "head")


class Unreadable(Exception):
    """This file will never work, so trying again is pointless."""


def extension(name):
    found = re.search(r"\.([A-Za-z0-9]+)\Z", name or "")
    return found[1].lower() if found else ""


def squeezed(parts):
    return " ".join("".join(parts).split())


def span(attributes, name):
    text = attributes.get(name) or ""
    return max(1, min(int(text), 200)) if text.isascii() and text.isdigit() and len(text) < 5 else 1


def table_lines(rows):
    """Markdown rows from [[(text, colspan, rowspan)]]."""
    grid, hanging = [], {}  # column: (text, rows left)
    for row in rows:
        line, cells = [], list(row)
        while cells or len(line) in hanging:
            column = len(line)
            if column in hanging:
                text, left = hanging.pop(column)
                if left > 1:
                    hanging[column] = (text, left - 1)
                line.append(text)
                continue
            text, wide, tall = cells.pop(0)
            for _ in range(wide):
                if tall > 1:
                    hanging[len(line)] = (text, tall - 1)
                line.append(text)
        if any(line):
            grid.append(line)
    if not grid:
        return ""
    width = max(map(len, grid))
    lines = ["| " + " | ".join(line + [""] * (width - len(line))) + " |" for line in grid]
    return "\n".join([lines[0], "|" + "---|" * width, *lines[1:]])


class Markdown(HTMLParser):
    def __init__(self):
        super().__init__()
        self.found, self.text, self.start = [], [], ""
        self.rows, self.cell, self.depth, self.skipping = None, None, 0, None

    def flush(self):
        if self.cell is not None:
            self.text.append(" ")  # blocks inside a cell stay in it
            return
        text = squeezed(self.text)
        if text:
            self.found.append((self.start, self.start + text))
        self.text, self.start = [], ""

    def end_cell(self):
        if self.cell is not None:
            self.rows[-1].append((squeezed(self.text).replace("|", "\\|"), *self.cell))
            self.text, self.cell = [], None

    def handle_starttag(self, tag, attrs):
        if self.skipping:
            return
        if tag in SKIPPED:
            self.skipping = tag
        elif tag == "table":
            self.flush()
            self.depth += 1
            if self.depth == 1:
                self.rows = []
        elif tag == "tr" and self.depth == 1:
            self.end_cell()
            self.rows.append([])
        elif tag in ("td", "th") and self.depth == 1:
            self.end_cell()
            if not self.rows:
                self.rows.append([])
            attributes = dict(attrs)
            self.text, self.cell = [], (span(attributes, "colspan"), span(attributes, "rowspan"))
        elif tag in BLOCKS or tag == "li":
            self.flush()
            if self.cell is None:
                if tag in HEADINGS:
                    self.start = f"{'#' * int(tag[1])} "
                elif tag == "li":
                    self.start = "- "
        elif tag in ("br", "td", "th", "tr"):
            self.text.append(" ")

    def handle_endtag(self, tag):
        if self.skipping:
            if tag == self.skipping or (self.skipping == "head" and tag == "head"):
                self.skipping = None
        elif tag == "table" and self.depth:
            self.depth -= 1
            if not self.depth:
                self.end_cell()
                table = table_lines(self.rows)
                self.rows, self.text = None, []
                if table:
                    self.found.append(("", table))
        elif tag in ("td", "th") and self.depth == 1:
            self.end_cell()
        elif tag in BLOCKS or tag == "li":
            self.flush()

    def handle_data(self, data):
        if not self.skipping:
            self.text.append(data)


def html_to_markdown(html):
    parser = Markdown()
    parser.feed(html)
    parser.close()
    while parser.depth:  # a table that was never closed
        parser.handle_endtag("table")
    parser.flush()
    text, before = "", None
    for start, block in parser.found:
        joined = "\n" if start == before == "- " else "\n\n"
        text += (joined if text else "") + block
        before = start
    return text


def decoded(data):
    return data.decode("utf-8-sig", "replace")


def html_text(data):
    named = re.search(rb"charset=[\"']?([A-Za-z0-9_-]+)", data[:4096])
    try:
        encoding = codecs.lookup(named[1].decode()).name if named else "utf-8"
        return data.decode("utf-8-sig" if encoding == "utf-8" else encoding, "replace")
    except (LookupError, UnicodeError):
        return decoded(data)


def pdf_pages(data):
    document = pypdfium2.PdfDocument(data)
    try:
        pages = []
        for page in document:
            words = page.get_textpage()
            text = words.get_text_range()
            words.close()
            page.close()
            # pdfium marks a word split across lines with its own character
            pages.append(re.sub(r"[\ufffe\x02](\r?\n)?", lambda m: "-\n", text)
                         .replace("\r\n", "\n"))
        return pages
    finally:
        document.close()


def docx_html(data):
    with zipfile.ZipFile(io.BytesIO(data)) as package:
        if sum(part.file_size for part in package.infolist()) > MAX_UNZIPPED:
            raise Unreadable("This DOCX is too large once unpacked")
    return mammoth.convert_to_html(io.BytesIO(data), convert_image=lambda image: []).value


def text_of(name, data):
    kind = extension(name)
    try:
        if kind == "pdf":
            text = pages_to_markdown(pdf_pages(data))
        elif kind == "docx":
            text = html_to_markdown(docx_html(data))
        elif kind == "html":
            text = html_to_markdown(html_text(data))
        else:
            text = decoded(data)
    except Unreadable:
        raise
    except Exception as error:  # whatever a damaged file sets off in the three readers
        raise Unreadable(f"Text extraction failed: {error or type(error).__name__}") from error
    return text.replace("\x00", "")
