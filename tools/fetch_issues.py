"""Download each item's whole-issue PDF once, slowly, and extract its text layer.

Usage: python tools/fetch_issues.py [items.jsonl] [out_dir]
For every item: data/issues/<sha1 of pdf url>.pdf and .txt (pdftotext -layout).
A file already on disk is never downloaded again. One download every 5 seconds.
"""
import hashlib, json, os, subprocess, sys, time, urllib.request

ITEMS = sys.argv[1] if len(sys.argv) > 1 else "data/sample_items.jsonl"
OUT = sys.argv[2] if len(sys.argv) > 2 else "data/issues"
os.makedirs(OUT, exist_ok=True)

items = [json.loads(l) for l in open(ITEMS, encoding="utf-8") if l.strip()]
total_bytes = 0
for n, it in enumerate(items, 1):
    key = hashlib.sha1(it["pdf"].encode()).hexdigest()[:16]
    pdf, txt = os.path.join(OUT, key + ".pdf"), os.path.join(OUT, key + ".txt")
    if not os.path.exists(pdf):
        for attempt in range(4):
            try:
                data = urllib.request.urlopen(it["pdf"], timeout=120).read()
                break
            except Exception as e:
                print(f"{n}: retry {attempt} {type(e).__name__}", flush=True)
                time.sleep(30 * (attempt + 1))
        else:
            print(f"{n}: FAILED; stopping", flush=True)
            break
        time.sleep(5)  # after every request, also failed ones
        if not data.startswith(b"%PDF"):
            with open(os.path.join(OUT, key + ".bad"), "wb") as f:
                f.write(data)  # keep it to see what the server sent
            print(f"{n}: not a PDF ({len(data)} bytes), saved as {key}.bad; stopping", flush=True)
            break  # the server may be refusing us: stop rather than keep asking
        with open(pdf, "wb") as f:
            f.write(data)
    size = os.path.getsize(pdf)
    total_bytes += size
    if not os.path.exists(txt):
        subprocess.run(["pdftotext", "-layout", "-enc", "UTF-8", pdf, txt], check=False)
    chars = len(open(txt, encoding="utf-8", errors="replace").read()) if os.path.exists(txt) else 0
    print(f"{n:2}/{len(items)} {size/1e6:5.1f} MB  text {chars:6} chars  {it['issued']} {it['newspaper'][:30]}", flush=True)
print(f"total {total_bytes/1e6:.1f} MB in {OUT}")
