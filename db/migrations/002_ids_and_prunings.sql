-- 1. Database-issued readable IDs.
--    farmer_id / farm_id were "issued by ingest"; issuing them in the DB means
--    the API and the future Forms ingest share one counter and can't collide.
--    Format: KMF00001 (farmer), KMP00001 (farm plot).

CREATE SEQUENCE IF NOT EXISTS farmer_id_seq;
ALTER TABLE farmers
    ALTER COLUMN farmer_id SET DEFAULT 'KMF' || lpad(nextval('farmer_id_seq')::text, 5, '0');

CREATE SEQUENCE IF NOT EXISTS farm_id_seq;
ALTER TABLE farms
    ALTER COLUMN farm_id SET DEFAULT 'KMP' || lpad(nextval('farm_id_seq')::text, 5, '0');

-- 2. Pruning events — the risk engine needs a pruning date per farm to
--    compute GDD and growth stage. Maharashtra grapes are pruned twice a
--    year: 'back' (foundation, ~April) and 'forward' (fruit, ~Sep–Oct).

CREATE TABLE prunings (
    pruning_id    BIGSERIAL PRIMARY KEY,
    farm_id       TEXT NOT NULL REFERENCES farms ON DELETE CASCADE,
    pruning_date  DATE NOT NULL,
    pruning_type  TEXT NOT NULL CHECK (pruning_type IN ('back', 'forward')),
    notes         TEXT,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (farm_id, pruning_date)
);

CREATE INDEX idx_prunings_farm_date ON prunings (farm_id, pruning_date DESC);
