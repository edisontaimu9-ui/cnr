"""Document text to chunks for the knowledge base, ported from ragPipeline.js. Pure.

Headings are kept with what follows them, tables are kept whole, and each chunk knows its pages.
"""

import math
import re
from collections import Counter

from cnr_api.research import jsvalues as js

MAX_CHARS, MIN_CHARS = 1200, 150
# "4.5.3. What are the indications of ...?", not a wrapped sentence that starts with a number
NUMBERED = re.compile(r"\d{1,2}\.(?:\d{1,2}\.?)*\s+([A-Z].{2,110})", re.ASCII)
PAGE = re.compile(r"<!--p:(\d+)-->", re.ASCII)
REFERENCE = re.compile(r"\[\d{1,3}\]\s+((?:[^\W\d_]|['\u2019-]){2,})\s+([^\W\d_]{1,3})[,\s]")
YEAR = re.compile(r"\b(?:19|20)\d{2}[;:.,]", re.ASCII)


def is_heading(line):
    found = NUMBERED.fullmatch(line)
    return bool(found) and not re.search(r"\.\s+[A-Z]", found[1]) and line[-1] not in ",;:"


def pages_to_markdown(pages):
    """Rebuild paragraphs from the raw lines of each page.

    Running headers and page numbers go, wrapped lines and split words are joined, and numbered
    section titles become headings. Each page starts with a marker that chunks() reads.
    """
    lines = [[js.trim(line) for line in page.split("\n")] for page in pages]
    seen = Counter(line for page in lines for line in set(page) if line)
    repeated = max(3, math.ceil(len(pages) * 0.3))
    paragraphs, current = [], []

    def flush():
        if current:
            paragraphs.append(js.trim(re.sub(r"\s+", " ", " ".join(current))))
            current.clear()

    for number, page in enumerate(lines, 1):
        flush()
        paragraphs.append(f"<!--p:{number}-->")
        for line in page:
            if (not line or re.fullmatch(r"\d{3,5}", line, re.ASCII)
                    or (len(line) < 160 and seen[line] >= repeated)):
                continue
            if is_heading(line):
                flush()
                paragraphs.append(f"## {line}")
            elif (current and re.search(r"[A-Za-z]-\Z", current[-1])
                    and re.match(r"[a-z]", line)):
                current[-1] = current[-1][:-1] + line
            else:
                current.append(line)
    flush()
    return "\n\n".join(paragraphs)


def split_text(text, limit):
    """Pieces of up to `limit` characters, cut between sentences where possible."""
    if len(text) <= limit:
        return [text]
    out, current = [], ""
    for sentence in re.split(r"(?<=[.!?])\s+", text):
        if current and len(js.trim(f"{current} {sentence}")) > limit:
            out.append(js.trim(current))
            current = sentence
        else:
            current = js.trim(f"{current} {sentence}")
        while len(current) > limit:
            cut = current.rfind(" ", 0, limit + 1)
            if cut < limit * 0.5:
                cut = limit
            out.append(js.trim(current[:cut]))
            current = js.trim(current[cut:])
    return [*out, js.trim(current)] if current else out


def split_table(lines, limit):
    """A long table in parts, each starting with the header row."""
    whole = "\n".join(lines)
    if len(whole) <= limit * 2:
        return [whole]
    head, out, current = lines[:2], [], []
    start = size = len("\n".join(head))
    for row in lines[2:]:
        if current and size + len(row) + 1 > limit * 1.5:
            out.append("\n".join(head + current))
            current, size = [], start
        current.append(row)
        size += len(row) + 1
    return [*out, "\n".join(head + current)] if current else out


def blocks_of(text):
    """[(heading, page, "text" or "table", lines)]"""
    blocks, heading, page, kind, held = [], None, None, "text", []

    def flush():
        if held:
            blocks.append((heading, page, kind, list(held)))
            held.clear()

    for raw in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        line = raw.rstrip(js.SPACE)
        marker, title = PAGE.fullmatch(line), re.fullmatch(r"#{1,6}\s+(.+)", line)
        if marker or title or not js.trim(line):
            flush()
            if marker:
                page = int(marker[1])
            elif title:
                heading = js.trim(title[1])
            continue
        now = "table" if re.match(r"\s*\|", line) else "text"
        if now != kind:
            flush()
            kind = now
        held.append(line)
    flush()
    return blocks


def chunks(text, limit=MAX_CHARS, least=MIN_CHARS):
    """[{type, heading, page, page_end, content}]"""
    found, current = [], None
    for heading, page, kind, lines in blocks_of(text):
        if kind == "table":
            current = None
            found += [{"type": "table", "heading": heading, "page": page, "page_end": page,
                       "body": part} for part in split_table(lines, limit)]
            continue
        for piece in split_text(js.trim("\n".join(lines)), limit):
            if (current and current["heading"] == heading
                    and len(current["body"]) + len(piece) + 2 <= limit):
                current["body"] += f"\n\n{piece}"
                current["page_end"] = page
            else:
                current = {"type": "text", "heading": heading, "page": page, "page_end": page,
                           "body": piece}
                found.append(current)
    merged = []
    for chunk in found:
        before = merged[-1] if merged else None
        if (before and chunk["type"] == before["type"] == "text"
                and before["heading"] == chunk["heading"] and len(chunk["body"]) < least):
            before["body"] += f"\n\n{chunk['body']}"
            before["page_end"] = chunk["page_end"]
        else:
            merged.append(chunk)
    for chunk in merged:
        body = chunk.pop("body")
        chunk["content"] = f"{chunk['heading']}\n\n{body}" if chunk["heading"] else body
    return merged


def is_bibliography(content):
    """Mostly a numbered reference list: "[12] Surname AB, ... 2019;33:1-9"."""
    references = sum(name[0].isupper() and initials.isupper()
                     for name, initials in REFERENCE.findall(content))
    return references >= 2 and len(YEAR.findall(content)) >= 3


def without_bibliography(found):
    return [chunk for chunk in found if not is_bibliography(chunk["content"])]
