"""Chunks match the old API's on made-up text, and documents turn into clean markdown."""

import io
import json
import zipfile
from pathlib import Path

import pytest

from cnr_api.ai import chunking, extract

FIXTURE = json.loads((Path(__file__).parent / "fixtures" / "rag_chunks.json").read_text("utf-8"))


def test_chunks_match_the_old_api():
    for case in FIXTURE["chunk"]:
        options = case["o"]
        found = chunking.chunks(case["text"], options.get("maxChars", chunking.MAX_CHARS),
                                options.get("minChars", chunking.MIN_CHARS))
        assert found == [
            {"page_end" if k == "pageEnd" else k: v for k, v in c.items()} for c in case["out"]]


def test_pages_match_the_old_api():
    for case in FIXTURE["pages"]:
        assert chunking.pages_to_markdown(case["pages"]) == case["out"]


def test_bibliographies_match_the_old_api():
    for case in FIXTURE["refs"]:
        kept = chunking.without_bibliography([{"content": case["content"]}])
        assert len(kept) == 1 - case["dropped"], case


def pdf(*pages):
    """A tiny PDF with one list of lines per page."""
    kids = " ".join(f"{4 + 2 * i} 0 R" for i in range(len(pages)))
    objects = ["<</Type/Catalog/Pages 2 0 R>>",
               f"<</Type/Pages/Count {len(pages)}/Kids[{kids}]>>",
               "<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>"]
    for i, lines in enumerate(pages):
        text = "BT /F1 12 Tf 14 TL 50 700 Td " + " ".join(f"({x}) Tj T*" for x in lines) + " ET"
        objects += [(f"<</Type/Page/Parent 2 0 R/MediaBox[0 0 595 842]/Contents {5 + 2 * i} 0 R"
                    "/Resources<</Font<</F1 3 0 R>>>>>>"),
                    f"<</Length {len(text)}>>stream\n{text}\nendstream"]
    out, offsets = "%PDF-1.4\n", []
    for number, body in enumerate(objects, 1):
        offsets.append(len(out))
        out += f"{number} 0 obj{body}endobj\n"
    table = "".join(f"{o:010} 00000 n \n" for o in offsets)
    return (f"{out}xref\n0 {len(offsets) + 1}\n0000000000 65535 f \n{table}trailer<</Size "
            f"{len(offsets) + 1}/Root 1 0 R>>\nstartxref\n{len(out)}\n%%EOF").encode()


def test_pdf():
    data = pdf(["1.2. What is a made-up sign?", "The child was screen-", "ed twice."], ["Page two."])
    assert extract.text_of("A.PDF", data) == (
        "<!--p:1-->\n\n## 1.2. What is a made-up sign?\n\nThe child was screened twice.\n\n"
        "<!--p:2-->\n\nPage two.")


def docx(body):
    word = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
    relations = "http://schemas.openxmlformats.org/package/2006/relationships"
    office = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as package:
        package.writestr("[Content_Types].xml", (
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.'
            'relationships+xml"/><Override PartName="/word/document.xml" ContentType="application/'
            'vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>'))
        package.writestr("_rels/.rels", (
            f'<Relationships xmlns="{relations}"><Relationship Id="r1" '
            f'Type="{office}/officeDocument" Target="word/document.xml"/></Relationships>'))
        package.writestr("word/document.xml",
                         f'<w:document xmlns:w="{word}"><w:body>{body}</w:body></w:document>')
    return out.getvalue()


def test_docx_repeats_merged_cells():
    def cell(text, extra=""):
        return f"<w:tc><w:tcPr>{extra}</w:tcPr><w:p><w:r><w:t>{text}</w:t></w:r></w:p></w:tc>"

    row = "<w:tr>{}</w:tr>"
    table = "<w:tbl>" + row.format(cell("Dose", '<w:gridSpan w:val="2"/>')) + row.format(
        cell("Age", '<w:vMerge w:val="restart"/>') + cell("1 | 2")) + row.format(
        cell("", "<w:vMerge/>") + cell("3")) + "</w:tbl>"
    data = docx("<w:p><w:r><w:t>Before</w:t></w:r></w:p>" + table)
    assert extract.text_of("a.docx", data) == (
        "Before\n\n| Dose | Dose |\n|---|---|\n| Age | 1 \\| 2 |\n| Age | 3 |")


def test_html():
    data = (b"<html><head><title>T</title><style>x</style></head><body><h2>H &amp; x</h2>"
            b"<p>a <b>b</b><br>c</p><ul><li>1<li>2</ul><table><tr><th>A<th>B<tr><td>x<td>y"
            b"</table><script>bad()</script>end")
    assert extract.text_of("a.html", data) == (
        "## H & x\n\na b c\n\n- 1\n- 2\n\n| A | B |\n|---|---|\n| x | y |\n\nend")


def test_plain_text_loses_its_mark_and_nulls():
    assert extract.text_of("a.txt", b"\xef\xbb\xbfa\x00b\xff") == "ab\ufffd"


@pytest.mark.parametrize("name", ["a.pdf", "a.docx"])
def test_a_damaged_file_is_unreadable(name):
    with pytest.raises(extract.Unreadable, match="Text extraction failed"):
        extract.text_of(name, b"not a document")


def test_a_zip_bomb_is_refused(monkeypatch):
    monkeypatch.setattr(extract, "MAX_UNZIPPED", 100)
    with pytest.raises(extract.Unreadable, match="too large"):
        extract.text_of("a.docx", docx(""))
