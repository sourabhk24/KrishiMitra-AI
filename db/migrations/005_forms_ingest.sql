-- 005: Google Forms → DB ingest (backend/app/ingest.py).

-- 1. The Weekly form gains a required "mobile number" question (the farmer
--    can't know their KMF id). Column name = the form field name.
ALTER TABLE weekly_observations ADD COLUMN mobile_number TEXT;

-- 2. Re-importing the same export must never duplicate rows: one row per
--    Forms response. (A registration creates one farmer AND one farm, each
--    carrying the same response id.)
CREATE UNIQUE INDEX farmers_source_response_uq ON farmers (source_response_id);
CREATE UNIQUE INDEX farms_source_response_uq ON farms (source_response_id);
CREATE UNIQUE INDEX weekly_source_response_uq ON weekly_observations (source_response_id);
CREATE UNIQUE INDEX harvest_source_response_uq ON harvest_reports (source_response_id);

-- 3. Responses that could not be imported (no matching farmer, bad value,
--    duplicate registration). Every import run retries them, so a weekly row
--    waiting for its farmer's registration goes in once that is imported.
CREATE TABLE ingest_rejects (
    reject_id           BIGSERIAL PRIMARY KEY,
    form                TEXT NOT NULL CHECK (form IN ('registration', 'weekly')),
    source_response_id  TEXT NOT NULL UNIQUE,
    submitted_at        TIMESTAMPTZ,
    reason              TEXT NOT NULL,
    answers             JSONB NOT NULL,        -- the raw row, field -> answer text
    first_seen_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
    last_tried_at       TIMESTAMPTZ NOT NULL DEFAULT now()
);
