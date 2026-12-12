-- The word-by-word merge of an item's versions (POST /admin/consensus).
ALTER TABLE items ADD COLUMN consensus_text TEXT;   -- merged text; [CONFLICT: ...] marks three-way splits
ALTER TABLE items ADD COLUMN consensus TEXT;        -- JSON: crews, conflicts, outvoted readings
ALTER TABLE items ADD COLUMN consensus_at TEXT;
