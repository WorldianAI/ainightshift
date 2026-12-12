"""Rebuild an issue's text column by column from the PDF's own OCR layer.

Usage: python -X utf8 tools/column_text.py data/issues/<id>.pdf [...]
Writes data/issues/<id>.cols.txt next to each PDF.

The library's PDFs carry an OCR text layer (ABBYY, 2022) that is already split
into blocks, and each block sits inside one newspaper column. The older .txt
reads straight across the page, so the columns come out interleaved line by
line. Here each page is cut into bands at headings that span several columns,
and inside a band the columns are read left to right, each from top to bottom.
Nothing is guessed: the words and their order inside a block are the OCR's own.
Needs PyMuPDF (pip install pymupdf).
"""
import sys
import pymupdf

SPAN = 2.5        # a block wider than this many columns (masthead, page-wide headline) starts a new band


def page_text(page):
    blocks = [b for b in page.get_text("blocks") if b[6] == 0 and b[4].strip()]
    if not blocks:
        return ""
    # Column width = the typical width of a body block (one holding several lines).
    body = sorted(b[2] - b[0] for b in blocks if b[4].count("\n") >= 3) or [page.rect.width]
    width = body[len(body) // 2]
    left = min(b[0] for b in blocks)
    col_of = lambda b: max(0, round((b[0] - left) / width))

    # Very wide blocks cut the page into bands, read one after the other.
    wide = sorted((b for b in blocks if (b[2] - b[0]) > SPAN * width), key=lambda b: b[1])
    cuts = [-1.0] + [b[1] for b in wide] + [page.rect.height + 1]
    out = []
    for top, bottom in zip(cuts, cuts[1:]):
        band = [b for b in blocks if top <= b[1] < bottom]
        if not band:
            continue
        head = [b for b in band if (b[2] - b[0]) > SPAN * width]
        for b in head:
            out.append("## " + " ".join(b[4].split()))
        rest = [b for b in band if b not in head]
        for c in sorted({col_of(b) for b in rest}):
            parts = [b[4].rstrip() for b in sorted((b for b in rest if col_of(b) == c), key=lambda b: b[1])]
            out.append(f"--- column {c + 1} ---\n" + "\n".join(parts))
    return "\n".join(out)


def main(paths):
    for path in paths:
        doc = pymupdf.open(path)
        text = "\n".join(f"=== page {i + 1} ===\n{page_text(p)}" for i, p in enumerate(doc))
        out = path[:-4] + ".cols.txt"
        open(out, "w", encoding="utf-8").write(text + "\n")
        print(f"{out}: {len(doc)} pages, {len(text)} chars")


if __name__ == "__main__":
    main(sys.argv[1:])
