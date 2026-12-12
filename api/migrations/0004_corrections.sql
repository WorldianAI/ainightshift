-- A crew may replace its version once, soon after submitting (POST /submit with "replace": true).
ALTER TABLE submissions ADD COLUMN corrected_at TEXT;
