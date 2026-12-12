"""Pick a small random sample of Varna items that are safe to use, for testing.

Safe means (see the legal rules): rights CC0 or Public Domain Mark, issue dated
before 1956, and no named personal author (no dcCreator anywhere in the record).
At most one item per newspaper issue, so the sample is varied.

Usage: EUROPEANA_KEY=... python tools/pick_safe_items.py [count] [out.jsonl]
Writes one JSON object per item (default data/sample_items.jsonl). Polite: pauses
between requests. The key is sent only in the X-Api-Key header and never printed.
"""
import json, os, sys, time, urllib.parse, urllib.request

KEY = os.environ["EUROPEANA_KEY"]
COUNT = int(sys.argv[1]) if len(sys.argv) > 1 else 20
OUT = sys.argv[2] if len(sys.argv) > 2 else "data/sample_items.jsonl"
API = "https://api.europeana.eu/record/v2"
PROVIDER = 'DATA_PROVIDER:"Public Library Pencho Slaveykov, Varna"'
SAFE_RIGHTS = {
    "http://creativecommons.org/publicdomain/zero/1.0/",
    "http://creativecommons.org/publicdomain/mark/1.0/",
}


def get(url):
    req = urllib.request.Request(url, headers={"X-Api-Key": KEY})
    for attempt in range(5):
        try:
            return json.load(urllib.request.urlopen(req, timeout=60))
        except Exception as e:
            print("retry", attempt, type(e).__name__, flush=True)
            time.sleep(5 * (attempt + 1))
    sys.exit("giving up")


def first(lang_map, *langs):
    for l in langs:
        if lang_map and lang_map.get(l):
            return lang_map[l][0]
    return ""


def full_record(item_id):
    """Provider fields from the full record: newspaper, creator, title, type, date."""
    rec = get(f"{API}{item_id}.json")["object"]
    p = next((x for x in rec["proxies"] if not x.get("europeanaProxy")), rec["proxies"][0])
    return {
        "newspaper": first(p.get("dcSource"), "bg", "def"),
        "creator": [v for vals in (p.get("dcCreator") or {}).values() for v in vals],
        "title": first(p.get("dcTitle"), "bg", "def"),
        "type": first(p.get("dcType"), "bg"),
        "issued": first(p.get("dctermsIssued"), "def").lstrip("#"),
        "subjects": (p.get("dcSubject") or {}).get("bg", []),
        "desc": first(p.get("dcDescription"), "bg", "def")[:300],
    }


os.makedirs(os.path.dirname(OUT) or ".", exist_ok=True)
picked, seen_issues, checked = [], set(), 0
while len(picked) < COUNT and checked < 2000:
    q = urllib.parse.urlencode({"query": "*", "qf": PROVIDER, "rows": "100",
                                "profile": "rich", "sort": "random"})
    for i in get(f"{API}/search.json?{q}").get("items", []):
        checked += 1
        rights = (i.get("rights") or [""])[0]
        issued = next((t.lstrip("#") for t in i.get("edmTimespan", []) if t.startswith("#")), "")
        pdf = (i.get("edmIsShownBy") or [""])[0]
        if rights not in SAFE_RIGHTS or not issued or issued >= "1956-01-01":
            continue
        if i.get("dcCreator") or not pdf or pdf in seen_issues:
            continue
        time.sleep(0.5)
        r = full_record(i["id"])
        if r["creator"] or not r["title"] or (r["issued"] and r["issued"] >= "1956-01-01"):
            continue  # signed, untitled or late on closer look: skip
        seen_issues.add(pdf)
        picked.append({
            "id": i["id"], "title": r["title"], "type": r["type"], "issued": r["issued"] or issued,
            "newspaper": r["newspaper"], "rights": rights, "pdf": pdf,
            "page": (i.get("edmIsShownAt") or [""])[0], "subjects": r["subjects"], "desc": r["desc"],
        })
        print(f"{len(picked)}/{COUNT} picked ({checked} checked)", flush=True)
        if len(picked) >= COUNT:
            break
    time.sleep(1)

with open(OUT, "w", encoding="utf-8") as f:
    for p in picked:
        f.write(json.dumps(p, ensure_ascii=False) + "\n")
print(f"done: {len(picked)} items from {checked} checked -> {OUT}")
