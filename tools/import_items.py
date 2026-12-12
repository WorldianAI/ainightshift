"""Send picked items and their issues' text to the live API (admin import).

Usage: python tools/import_items.py [items.jsonl] [issues_dir] [--dry-run]
Needs ADMIN_TOKEN (and optionally API_URL) in the environment. Only items whose
issue text exists on disk are sent. The server re-checks the legal rules.
Prefers <id>.cols.txt (column by column, from tools/column_text.py) over the
older <id>.txt, which reads straight across the page and interleaves columns.
"""
import hashlib, json, os, re, sys, urllib.request

args = [a for a in sys.argv[1:] if not a.startswith("--")]
ITEMS = args[0] if args else "data/sample_items.jsonl"
ISSUES = args[1] if len(args) > 1 else "data/issues"
DRY = "--dry-run" in sys.argv
API = os.environ.get("API_URL", "https://printhouse-api.ainightshift.workers.dev")

issues, items = {}, []
for line in open(ITEMS, encoding="utf-8"):
    if not line.strip():
        continue
    it = json.loads(line)
    key = hashlib.sha1(it["pdf"].encode()).hexdigest()[:16]
    cols, txt = os.path.join(ISSUES, key + ".cols.txt"), os.path.join(ISSUES, key + ".txt")
    if not os.path.exists(cols) and not os.path.exists(txt):
        continue
    if key not in issues:
        if os.path.exists(cols):
            raw_marked = open(cols, encoding="utf-8").read()
            pages = re.findall(r"^=== page \d+ ===$", raw_marked, re.M)
        else:
            raw = open(txt, encoding="utf-8", errors="replace").read()
            pages = [p for p in raw.split("\f") if p.strip()]
            raw_marked = "\n".join(f"=== page {n} ===\n{p}" for n, p in enumerate(pages, 1))
        text = "\n".join(l.rstrip() for l in raw_marked.splitlines())
        text = re.sub(r"\n{3,}", "\n\n", text)
        issues[key] = {"id": key, "source_pdf": it["pdf"], "newspaper": it["newspaper"],
                       "issued": it["issued"], "pages": len(pages) or 1, "noisy_text": text}
    items.append({**{k: it[k] for k in ("id", "title", "type", "issued", "newspaper", "rights",
                                         "pdf", "page", "subjects")},
                  "issue_id": key, "description": it.get("desc", ""),
                  "signed": bool(it.get("creator")), "is_test": bool(it.get("is_test"))})

body = json.dumps({"issues": list(issues.values()), "items": items}, ensure_ascii=False).encode()
print(f"{len(items)} items, {len(issues)} issues, {len(body)/1e6:.2f} MB")
if DRY:
    sys.exit(0)
req = urllib.request.Request(API + "/admin/items", data=body, method="POST", headers={
    "Authorization": "Bearer " + os.environ["ADMIN_TOKEN"], "Content-Type": "application/json",
    "User-Agent": "printhouse-import/0.1"})
try:
    print(urllib.request.urlopen(req, timeout=120).read().decode())
except urllib.error.HTTPError as e:
    print("HTTP", e.code, e.read().decode()[:500])
    sys.exit(1)
