-- Daily disease-risk runs (P1 alerts).
--
-- risk_assessments: the latest engine output per farm × day × disease.
--   Re-running the job for the same day overwrites (upsert), so forecasts
--   are refreshed as the weather forecast changes.
-- alerts: notification events. One alert per risk "episode": a new alert
--   is created only when a disease turns high and the farm has no recent
--   alert for that disease (dedup window enforced in the app).

CREATE TABLE risk_assessments (
    farm_id         TEXT NOT NULL REFERENCES farms ON DELETE CASCADE,
    assessed_for    DATE NOT NULL,                 -- the day the risk applies to
    disease         TEXT NOT NULL,                 -- trigger_matrix key, e.g. powdery_mildew
    level           TEXT NOT NULL CHECK (level IN ('low', 'medium', 'high')),
    weather_level   TEXT NOT NULL CHECK (weather_level IN ('low', 'medium', 'high')),
    stage           TEXT,
    gdd_cumulative  NUMERIC(8,1),
    is_forecast     BOOLEAN NOT NULL,
    reasons         TEXT[],
    engine_version  TEXT NOT NULL,
    assessed_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (farm_id, assessed_for, disease)
);

CREATE INDEX idx_risk_level ON risk_assessments (assessed_for, level);

CREATE TABLE alerts (
    alert_id        BIGSERIAL PRIMARY KEY,
    farm_id         TEXT NOT NULL REFERENCES farms ON DELETE CASCADE,
    farmer_id       TEXT NOT NULL REFERENCES farmers ON DELETE CASCADE,
    disease         TEXT NOT NULL,
    level           TEXT NOT NULL CHECK (level IN ('medium', 'high')),
    risk_from       DATE NOT NULL,                 -- first high day in the forecast
    message         TEXT NOT NULL,
    recipient       TEXT,                          -- number the message goes to
    status          TEXT NOT NULL DEFAULT 'pending'
                    CHECK (status IN ('pending', 'sent', 'failed', 'skipped')),
    channel         TEXT,                          -- 'log' now; 'whatsapp' later
    error           TEXT,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    sent_at         TIMESTAMPTZ,
    UNIQUE (farm_id, disease, risk_from)
);

CREATE INDEX idx_alerts_farm_disease ON alerts (farm_id, disease, risk_from DESC);
CREATE INDEX idx_alerts_status ON alerts (status);
