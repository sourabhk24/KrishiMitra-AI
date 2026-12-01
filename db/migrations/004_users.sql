-- API users (staff accounts). Farmers are NOT users here; farmer login
-- (mobile OTP) is a separate, later feature.
--
-- Roles:  viewer = read only · staff = read + write farm data
--         admin  = everything, incl. managing users and running the alert job
-- password_hash: "scrypt$<n>$<r>$<p>$<salt_b64>$<hash_b64>" (see backend/app/auth.py)

CREATE TABLE users (
    user_id        BIGSERIAL PRIMARY KEY,
    username       TEXT NOT NULL UNIQUE CHECK (username ~ '^[a-z0-9._-]{3,32}$'),
    full_name      TEXT,
    password_hash  TEXT NOT NULL,
    role           TEXT NOT NULL DEFAULT 'viewer' CHECK (role IN ('viewer', 'staff', 'admin')),
    is_active      BOOLEAN NOT NULL DEFAULT true,
    created_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
    last_login_at  TIMESTAMPTZ
);
