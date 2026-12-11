"""Resumable pull of Varna library item metadata from the Europeana Search API.

Usage: EUROPEANA_KEY=... python3 tools/europeana_pull.py [out.jsonl]
Writes one JSON object per item; saves the paging cursor in <out>.cursor so a
stopped run continues where it left off. Polite: ~2.5 requests per second.
"""
import json, os, sys, time, urllib.parse, urllib.request

KEY = os.environ["EUROPEANA_KEY"]
OUT = sys.argv[1] if len(sys.argv) > 1 else "varna_meta.jsonl"
CUR = OUT + ".cursor"
BASE = "https://api.europeana.eu/record/v2/search.json"
PROVIDER = 'DATA_PROVIDER:"Public Library Pencho Slaveykov, Varna"'

cursor = open(CUR).read().strip() if os.path.exists(CUR) else "*"
n = sum(1 for _ in open(OUT)) if os.path.exists(OUT) and cursor != "*" else 0
out = open(OUT, "a" if cursor != "*" else "w", encoding="utf-8")

while cursor:
    url = BASE + "?" + urllib.parse.urlencode(
        {"query": "*", "qf": PROVIDER, "rows": "100", "profile": "rich", "cursor": cursor})
    for attempt in range(6):
        try:
            req = urllib.request.Request(url, headers={"X-Api-Key": KEY})
            data = json.load(urllib.request.urlopen(req, timeout=60))
            break
        except Exception as e:  # network hiccup: back off and retry
            print("retry", attempt, e, flush=True)
            time.sleep(5 * (attempt + 1))
    else:
        sys.exit("giving up; rerun to resume")
    for i in data.get("items", []):
        out.write(json.dumps({
            "id": i["id"],
            "title": (i.get("title") or [""])[0],
            "type": ((i.get("dcTypeLangAware") or {}).get("bg") or [""])[0],
            "creator": i.get("dcCreator", []),
            "issued": next((t.lstrip("#") for t in i.get("edmTimespan", []) if t.startswith("#")), ""),
            "rights": i.get("rights", []),
            "pdf": (i.get("edmIsShownBy") or [""])[0],
            "page": (i.get("edmIsShownAt") or [""])[0],
            "desc": (i.get("dcDescription") or [""])[0][:300],
            "subjects": (i.get("dcSubjectLangAware") or {}).get("bg", []),
        }, ensure_ascii=False) + "\n")
        n += 1
    out.flush()
    cursor = data.get("nextCursor")
    open(CUR, "w").write(cursor or "")
    if n % 5000 < 100:
        print(n, flush=True)
    time.sleep(0.4)
print("done", n)
