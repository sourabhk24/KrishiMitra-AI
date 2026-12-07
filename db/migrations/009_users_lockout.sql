-- Staff login lockout, for when the API is on the public internet (Render):
-- 5 wrong passwords lock the account for 15 minutes (backend/app/auth.py).
-- Setting a new password unlocks it. Same idea as farmer_logins (008).

ALTER TABLE users
    ADD COLUMN failed_attempts  INTEGER NOT NULL DEFAULT 0,
    ADD COLUMN locked_until     TIMESTAMPTZ;
