-- 007: the Registration form is grape-only (Dec 2026); it no longer asks
-- for the main crop, so new farms default to grapes. The value is the
-- exact form/ref_crops string.
ALTER TABLE farms ALTER COLUMN main_crop SET DEFAULT 'द्राक्षे (Grapes)';
