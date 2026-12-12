"""Word-by-word consensus of the three crews' versions of each item.

Usage: python -X utf8 tools/consensus.py <round>     e.g. round5
Reads data/<round>.json (from compare_round.py), writes data/<round>_consensus.md.

How it works. Words are compared by a key that ignores case, punctuation, the
doubt markers and the old letters (ѣ=е, ѫ=ъ, ѭ=ю, і=и), the same folding the
API's agreement score uses. The version closest to the other two is the pivot.
Each other version is aligned to it (difflib), and every stretch where any
version differs becomes one region. In a region, if two of the three versions
read the same, that reading wins (majority). If all three differ, the region is
a conflict: only these go to the human editor. An item with no conflicts is
accepted on the consensus text. Paragraph breaks are words too ("¶").
"""
import difflib, itertools, json, re, sys, unicodedata

FOLD = str.maketrans("ѣѫѭіїѵ", "еъюиии")


def key(tok):
    if tok == "\n":
        return "¶"
    t = unicodedata.normalize("NFC", tok).lower()
    t = re.sub(r"\[(\?|\.\.\.|cut off)\]", "", t).translate(FOLD)
    return re.sub(r"[^\w]", "", t)


def tokens(text):
    out = []
    for line in (text or "").split("\n"):
        out += [w for w in line.split() if key(w) or w in ("[...]", "[?]")]
        out.append("\n")
    return out[:-1]


def similarity(a, b):
    return difflib.SequenceMatcher(None, [key(t) for t in a], [key(t) for t in b], autojunk=False).ratio()


def consensus(texts):
    toks = [tokens(t) for t in texts]
    n = len(toks)
    pivot = max(range(n), key=lambda i: sum(similarity(toks[i], toks[j]) for j in range(n) if j != i))
    P = toks[pivot]
    pk = [key(t) for t in P]
    others = [i for i in range(n) if i != pivot]
    spans, cand = [], {}
    for o in others:
        ok = [key(t) for t in toks[o]]
        c = {}
        for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, pk, ok, autojunk=False).get_opcodes():
            if tag == "equal":
                for k in range(i2 - i1 + 1):
                    c.setdefault(i1 + k, set()).add(j1 + k)
            else:
                spans.append([i1, i2])
                c.setdefault(i1, set()).add(j1)
                c.setdefault(i2, set()).add(j2)
        cand[o] = c
    # Merge overlapping or touching change spans into regions.
    regions = []
    for a, b in sorted(spans):
        if regions and a <= regions[-1][1]:
            regions[-1][1] = max(regions[-1][1], b)
        else:
            regions.append([a, b])

    out, majority, conflicts, pos = [], 0, [], 0
    for a, b in regions:
        out += P[pos:a]
        readings = {pivot: P[a:b]}
        for o in others:
            readings[o] = toks[o][min(cand[o][a]):max(cand[o][b])]
        keys = {i: " ".join(key(t) for t in r) for i, r in readings.items()}
        groups = {}
        for i in [pivot] + others:
            groups.setdefault(keys[i], []).append(i)
        best = max(groups.values(), key=len)
        if len(best) >= 2:
            majority += 1
            exact = [" ".join(readings[i]) for i in best]
            pick = max(best, key=lambda i: exact.count(" ".join(readings[i])))
            out += readings[pick]
        else:
            conflicts.append({i: " ".join(readings[i]).replace("\n", "¶") for i in [pivot] + others})
            out += ["⟦" + " ".join(P[a:b]).replace("\n", " ¶ ") + "⟧"]
        pos = b
    out += P[pos:]
    text = " ".join(out).replace(" \n ", "\n").replace("\n ", "\n").replace(" \n", "\n")
    return {"pivot": pivot, "regions": len(regions), "majority": majority, "conflicts": conflicts, "text": text}


def main(rnd):
    data = json.load(open(f"data/{rnd}.json", encoding="utf-8"))
    lines = [f"# {rnd}: word-by-word consensus (versions read at {data['read_at']})", "",
             "| item | API agreement | regions | settled by 2 of 3 | conflicts | result |", "|---|---|---|---|---|---|"]
    detail = []
    for it in data["items"]:
        vs = it["versions"]
        if len(vs) < 3:
            continue
        crews = [v["crew"] for v in vs]
        r = consensus([v["original_text"] for v in vs])
        result = "accepted" if not r["conflicts"] else f"editor: {len(r['conflicts'])} spot(s)"
        lines.append(f"| {it['title'][:40]} | {it['agreement']} | {r['regions']} | {r['majority']} | {len(r['conflicts'])} | {result} |")
        detail += ["", f"## {it['title']} ({it['issued']})", f"- pivot: {crews[r['pivot']]}"]
        for c in r["conflicts"]:
            detail.append("- conflict: " + " / ".join(f"{crews[i]}: «{t}»" for i, t in c.items()))
        detail += ["", "<details><summary>consensus text</summary>", "", r["text"], "", "</details>"]
    open(f"data/{rnd}_consensus.md", "w", encoding="utf-8").write("\n".join(lines + detail) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main(sys.argv[1])
