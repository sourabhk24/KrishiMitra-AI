-- Farmer app sign-in: mobile number + a 6-digit PIN given out by staff
-- (`python -m app.farmer_pins set KMF00001`). A separate table, not columns on
-- farmers, so the PIN hash never shows up in the generated /farmers API.
-- Too many wrong PINs lock the login for a while (failed_attempts/locked_until).

CREATE TABLE farmer_logins (
    farmer_id        TEXT PRIMARY KEY REFERENCES farmers ON DELETE CASCADE,
    pin_hash         TEXT NOT NULL,
    failed_attempts  INTEGER NOT NULL DEFAULT 0,
    locked_until     TIMESTAMPTZ,
    created_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
    last_login_at    TIMESTAMPTZ
);
