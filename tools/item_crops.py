"""Render image crops of an item's columns from the issue PDF (test helper for round 6).

Usage: python -X utf8 -W ignore tools/item_crops.py data/round5b.json data/crops
For each item it finds the PDF text blocks whose words mostly occur in a known
text of the item (here the round-5 merged text), and renders, per page, the area
around those blocks (plus room for the headline above and a few lines below) at 2x (about 144 dpi).
Pages with only a stray match (under 15 known words) are skipped.
Test only: real items would need a locator that does not depend on a transcript.
Needs PyMuPDF.
"""
import hashlib, json, os, re, sys, unicodedata
import pymupdf

FOLD = str.maketrans("ѣѫѭіїѵ", "еъюиии")


def words(t):
    t = unicodedata.normalize("NFC", t).lower().translate(FOLD)
    return [w for w in re.findall(r"\w+", t) if len(w) >= 4]


def main(listing, outdir):
    data = json.load(open(listing, encoding="utf-8"))
    meta = {json.loads(l)["id"]: json.loads(l) for l in open("data/sample_items.jsonl", encoding="utf-8") if l.strip()}
    index = []
    for it in data["items"]:
        m = meta.get(it["id"])
        if not m or not it.get("consensus_text"):
            continue
        key = hashlib.sha1(m["pdf"].encode()).hexdigest()[:16]
        doc = pymupdf.open(f"data/issues/{key}.pdf")
        known = set(words(it["consensus_text"].replace("⟦", " ").replace("⟧", " ")))
        groups = {}
        for pno, page in enumerate(doc):
            blocks = [b for b in page.get_text("blocks") if b[6] == 0]
            for b in blocks:
                w = words(b[4])
                if len(w) < 2 or sum(x in known for x in w) / len(w) < 0.6:
                    continue
                g = groups.setdefault(pno, [b[0], b[1], b[2], b[3], 0])
                g[:] = [min(g[0], b[0]), min(g[1], b[1]), max(g[2], b[2]), max(g[3], b[3]), g[4] + len(w)]
        files = []
        for pno, (x0, y0, x1, y1, n) in sorted(groups.items()):
            if n < 15:
                continue
            page = doc[pno]
            clip = pymupdf.Rect(x0 - 8, y0 - 90, x1 + 8, y1 + 60) & page.rect
            name = f"{it['issued']}_page{pno + 1}.png"
            page.get_pixmap(matrix=pymupdf.Matrix(2, 2), clip=clip).save(os.path.join(outdir, name))
            files.append(name)
        index.append({"title": it["title"], "issued": it["issued"], "newspaper": it["newspaper"], "files": files})
        print(it["issued"], it["title"][:30], files)
    json.dump(index, open(os.path.join(outdir, "index.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main(*sys.argv[1:3])
