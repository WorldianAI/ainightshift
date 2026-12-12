"""Save a test round's versions and write a short comparison report.

Usage: python tools/compare_round.py <round name>   e.g. round1
Needs ADMIN_TOKEN. Writes data/<round>.json (all versions) and data/<round>_report.md.
First asks the API to merge every item that has all its versions (POST /admin/consensus,
one item per request), so the report shows the final status and the editor's spots.
Measures per item: the API's agreement score, a character-level similarity,
how many sentences differ between versions, and whether category, people and
places match.
"""
import difflib, itertools, json, os, re, sys, time, unicodedata, urllib.error, urllib.request

ROUND = sys.argv[1]
API = os.environ.get("API_URL", "https://printhouse-api.ainightshift.workers.dev")
HEAD = {"Authorization": "Bearer " + os.environ["ADMIN_TOKEN"], "User-Agent": "printhouse-compare/0.1"}


def get_all():
    return json.load(urllib.request.urlopen(urllib.request.Request(API + "/admin/submissions", headers=HEAD), timeout=60))


for it in get_all()["items"]:
    if it["status"] in ("agreed", "disputed") and not it.get("consensus_at"):
        r = urllib.request.Request(API + "/admin/consensus", method="POST", data=json.dumps({"item_id": it["id"]}).encode(),
                                   headers={**HEAD, "Content-Type": "application/json"})
        try:
            print("merged:", json.load(urllib.request.urlopen(r, timeout=60)))
        except urllib.error.HTTPError as e:
            print("merge failed for", it["id"], e.code, e.read().decode()[:200])
        time.sleep(1)
data = get_all()
os.makedirs("data", exist_ok=True)
json.dump(data, open(f"data/{ROUND}.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)


def norm(t):
    t = unicodedata.normalize("NFC", t or "").lower()
    t = re.sub(r"\[(\?|\.\.\.|cut off)\]", " ", t)
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s]", " ", t)).strip()


def sentences(t):
    return [s for s in (norm(x) for x in re.split(r"(?<=[.!?])\s+|\n", t or "")) if len(s) > 3]


lines = [f"# {ROUND}: comparison ({data['read_at']})", ""]
summary = []
for it in data["items"]:
    vs = it["versions"]
    if len(vs) < 2:
        continue
    texts = [v["original_text"] for v in vs]
    char = min(difflib.SequenceMatcher(None, norm(a), norm(b), autojunk=False).ratio()
               for a, b in itertools.combinations(texts, 2))
    sents = [set(sentences(t)) for t in texts]
    every = set.intersection(*sents)
    union = set.union(*sents)
    cats = [v["category"] for v in vs]
    people = [sorted(v["people"]) for v in vs]
    lengths = [len(t) for t in texts]
    con = it.get("consensus") or {}
    spots = len(con.get("conflicts", [])) if con else None
    summary.append((it["title"], it["agreement"], char, len(every), len(union), it["status"], spots))
    lines += [
        f"## {it['title']} ({it['newspaper']}, {it['issued']})",
        f"- status: {it['status']}, API agreement: {it['agreement']}, character similarity (lowest pair): {char:.3f}",
        f"- sentences in all versions: {len(every)} of {len(union)} distinct",
        f"- lengths: {lengths}; confidence: {[v['confidence'] for v in vs]}",
        f"- category: {cats} ({'same' if len(set(cats)) == 1 else 'differs'})",
        f"- people: {'same' if all(p == people[0] for p in people) else 'differs'}: {people}",
        f"- consensus: {spots if spots is not None else 'not merged'} three-way spot(s)"
        + (f", {con.get('settled_by_majority')} of {con.get('regions')} differing stretches settled 2 of 3" if con else ""),
        *[f"  - " + " / ".join(f"{c}: «{t}»" for c, t in zip(con["crews"], x)) for x in con.get("conflicts", [])],
        "",
    ]
lines += ["## Summary", "", "| item | status | API agreement | editor spots | char similarity | shared sentences |", "|---|---|---|---|---|---|"]
for t, a, c, e, u, st, sp in summary:
    lines.append(f"| {t[:40]} | {st} | {a} | {sp} | {c:.3f} | {e}/{u} |")
open(f"data/{ROUND}_report.md", "w", encoding="utf-8").write("\n".join(lines) + "\n")
print(f"saved data/{ROUND}.json and data/{ROUND}_report.md ({len(summary)} items compared)")
