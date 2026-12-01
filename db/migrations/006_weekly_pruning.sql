-- 006: short Weekly form (Dec 2026) asks for the last pruning.
-- Column names = the form field names. Ingest also copies them into
-- `prunings`, which the risk engine reads.
ALTER TABLE weekly_observations
    ADD COLUMN last_pruning_date DATE,
    ADD COLUMN last_pruning_type TEXT;
