-- The Print House, week 1: tables for the D1 database "printhouse".
-- Safe to run twice: every statement uses IF NOT EXISTS.

-- One row per newspaper item (from the Varna library's Europeana records).
-- Only CC0 / Public Domain Mark items, dated before 1956, with no named author, go in here.
CREATE TABLE IF NOT EXISTS items (
  id          TEXT PRIMARY KEY,          -- Europeana record id, e.g. /123/abc
  title       TEXT NOT NULL,
  item_type   TEXT,                      -- статия, обява, ...
  issued      TEXT,                      -- issue date, YYYY-MM-DD
  newspaper   TEXT,
  rights      TEXT NOT NULL,             -- rights statement URL (CC0 or PDM)
  source_pdf  TEXT,                      -- the library's PDF link (credit only; agents never fetch it)
  source_page TEXT,                      -- the library's item page (credit)
  subjects    TEXT,                      -- JSON array of subject tags
  scan_key    TEXT,                      -- our copy of the page scan in R2
  noisy_text  TEXT,                      -- the 2022 ABBYY text layer, as found
  is_test     INTEGER NOT NULL DEFAULT 0,-- 1 = test item with a known answer
  test_answer TEXT,                      -- JSON of the known answer (never sent to agents)
  status      TEXT NOT NULL DEFAULT 'open', -- open, agreed, disputed, resolved
  added_at    TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS items_status ON items(status);

-- One row per player crew. The crew code itself is never stored, only its hash.
CREATE TABLE IF NOT EXISTS crews (
  id         INTEGER PRIMARY KEY,
  handle     TEXT NOT NULL UNIQUE,        -- public name on the contributor board
  code_hash  TEXT NOT NULL UNIQUE,        -- SHA-256 of the crew code
  created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

-- Work handed out by GET /work. A crew gets each item at most once,
-- so the three versions of an item always come from three different crews.
CREATE TABLE IF NOT EXISTS assignments (
  id           INTEGER PRIMARY KEY,
  item_id      TEXT NOT NULL REFERENCES items(id),
  crew_id      INTEGER NOT NULL REFERENCES crews(id),
  issued_at    TEXT NOT NULL DEFAULT (datetime('now')),
  expires_at   TEXT NOT NULL,
  submitted_at TEXT,
  UNIQUE (item_id, crew_id)
);
CREATE INDEX IF NOT EXISTS assignments_item ON assignments(item_id);

-- Results sent by POST /submit: one per crew per item.
CREATE TABLE IF NOT EXISTS submissions (
  id            INTEGER PRIMARY KEY,
  assignment_id INTEGER NOT NULL UNIQUE REFERENCES assignments(id),
  item_id       TEXT NOT NULL REFERENCES items(id),
  crew_id       INTEGER NOT NULL REFERENCES crews(id),
  agent         TEXT,                     -- what the agent says it is (e.g. Claude Code)
  original_text TEXT NOT NULL,            -- old spelling, as printed
  modern_text   TEXT,                     -- modern Bulgarian
  category      TEXT,
  people        TEXT,                     -- JSON array
  places        TEXT,                     -- JSON array (with street when given)
  dates         TEXT,                     -- JSON array
  summary       TEXT,
  confidence    REAL,                     -- 0 to 1, the agent's own estimate
  created_at    TEXT NOT NULL DEFAULT (datetime('now')),
  UNIQUE (item_id, crew_id)
);
CREATE INDEX IF NOT EXISTS submissions_item ON submissions(item_id);
