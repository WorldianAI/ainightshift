-- Week 1, second step: whole newspaper issues get their own table.
-- One issue (one PDF, usually 2-4 pages) holds many items, so its OCR text and
-- scan are stored once. Items gain the library's short description, which helps
-- agents find the item on the page (titles are in modern spelling, the print is not).
-- Run once, on the empty database.

CREATE TABLE IF NOT EXISTS issues (
  id          TEXT PRIMARY KEY,           -- first 16 hex of sha1(source_pdf)
  source_pdf  TEXT NOT NULL UNIQUE,       -- the library's PDF link (credit only)
  newspaper   TEXT,
  issued      TEXT,                       -- YYYY-MM-DD
  pages       INTEGER,
  noisy_text  TEXT,                       -- the 2022 ABBYY text layer of the whole issue
  scan_key    TEXT,                       -- our copy of the scan in R2 (later)
  added_at    TEXT NOT NULL DEFAULT (datetime('now'))
);

ALTER TABLE items ADD COLUMN issue_id TEXT REFERENCES issues(id);
ALTER TABLE items ADD COLUMN description TEXT;
ALTER TABLE items DROP COLUMN noisy_text;
ALTER TABLE items DROP COLUMN scan_key;
CREATE INDEX IF NOT EXISTS items_issue ON items(issue_id);
