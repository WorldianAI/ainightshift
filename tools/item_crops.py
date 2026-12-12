"""Render page images of an item's columns from the issue PDF, for crews to read.

Usage: python -X utf8 -W ignore tools/item_crops.py [items.jsonl] [outdir]
       (defaults: data/sample_items.jsonl, data/crops; only items whose PDF is in data/issues)

No transcript needed. The item is located like the API's excerpt: the PDF text
block whose words best match the title (and a little the description) is taken
as the headline. From there the crops cover whole columns: the headline's column
and the next one, each from the top of the headline's band (below the page
header) to the bottom of the page, cut
into tiles of at most TILE points high (with a small overlap) and rendered at 2x
(about 144 dpi), which crews read well. Files: <issued>_p<page>_c<col>_<part>.png.
Needs PyMuPDF.
"""
import hashlib, json, os, re, sys, unicodedata
import pymupdf

TILE, OVERLAP, COLS = 620, 30, 2


def fold(t):
    t = unicodedata.normalize("NFC", t).lower()
    t = re.sub(r"(?<=\b\w) (?=\w\b)", "", t)            # letter-spaced words
    t = t.translate(str.maketrans("ѣѫѭіїѵѳ", "еъюиииф"))
    return re.sub(r"[ъь](?=\W|$)", "", t)


def stems(t):
    return {w[:5] for w in re.findall(r"\w+", fold(t)) if len(w) >= 4}


def locate(doc, title, desc):
    t, d = stems(title), stems(desc or "") - stems(title)
    best = (0, None, None)
    for pno, page in enumerate(doc):
        blocks = [b for b in page.get_text("blocks") if b[6] == 0 and b[4].strip()]
        body = sorted(b[2] - b[0] for b in blocks if b[4].count("\n") >= 3) or [page.rect.width]
        for b in blocks:
            if b[2] - b[0] > 2.5 * body[len(body) // 2]:   # page-wide lines: mastheads, contents lists
                continue
            words = {w[:5] for w in re.findall(r"\w+", fold(b[4]))}
            score = 3 * len(t & words) + len(d & words) - (len(b[4]) > 400)  # short blocks look like headlines
            if score > best[0]:
                best = (score, pno, b)
    return best[1], best[2]


def crops(doc, pno, head, prefix, outdir):
    page = doc[pno]
    blocks = [b for b in page.get_text("blocks") if b[6] == 0 and b[4].strip()]
    body = sorted(b[2] - b[0] for b in blocks if b[4].count("\n") >= 3) or [page.rect.width]
    width = body[len(body) // 2]
    # Column starts from where body blocks actually begin (the column pitch is wider
    # than the text width, so stepping by the text width cuts the right edge off).
    starts = []
    for x in sorted(b[0] for b in blocks if b[4].count("\n") >= 3):
        if not starts or x - starts[-1][-1] > width / 2:
            starts.append([x])
        else:
            starts[-1].append(x)
    starts = [min(c) for c in starts]
    first = min(range(len(starts)), key=lambda i: abs(starts[i] - head[0]) if starts[i] <= head[0] + width / 2 else 1e9)
    # Start at the top of the headline's band: just below the nearest page-wide line
    # above it (page header, masthead), since a garbled headline may match lower down.
    wide = [b[3] for b in blocks if b[2] - b[0] > 2.5 * width and b[3] <= head[1] + 1]
    band_top = max(wide, default=0)
    files = []
    for c in range(first, min(first + COLS, len(starts))):
        x0 = starts[c] - 3
        x1 = min(page.rect.width, (starts[c + 1] if c + 1 < len(starts) else starts[c] + width + 12) + 2)
        inside = [b for b in blocks if x0 - 4 <= b[0] < x0 + width / 2 and b[3] > band_top]
        if not inside:
            continue
        top, bottom = band_top + 2, min(page.rect.height, max(b[3] for b in inside) + 10)
        part, y = 1, top
        while y < bottom - 20:
            end = bottom if bottom - y < TILE + 80 else y + TILE   # no thin last tile
            clip = pymupdf.Rect(x0, y, x1, end) & page.rect
            name = f"{prefix}_p{pno + 1}_c{c + 1}_{part}.png"
            page.get_pixmap(matrix=pymupdf.Matrix(2, 2), clip=clip).save(os.path.join(outdir, name))
            files.append(name)
            part, y = part + 1, end - OVERLAP if end < bottom else bottom
    return files


def main(items="data/sample_items.jsonl", outdir="data/crops"):
    os.makedirs(outdir, exist_ok=True)
    index = []
    for line in open(items, encoding="utf-8"):
        if not line.strip():
            continue
        it = json.loads(line)
        path = f"data/issues/{hashlib.sha1(it['pdf'].encode()).hexdigest()[:16]}.pdf"
        if not os.path.exists(path):
            continue
        doc = pymupdf.open(path)
        pno, head = locate(doc, it["title"], it.get("desc", ""))
        if head is None:
            print("not located:", it["title"])
            continue
        files = crops(doc, pno, head, it["issued"], outdir)
        index.append({"title": it["title"], "issued": it["issued"], "page": pno + 1,
                      "headline_block": " ".join(head[4].split())[:80], "files": files})
        print(it["issued"], it["title"][:30], "| page", pno + 1, "|", index[-1]["headline_block"][:50], "|", len(files), "tiles")
    json.dump(index, open(os.path.join(outdir, "index.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main(*sys.argv[1:3])
