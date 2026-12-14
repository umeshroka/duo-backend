-- 0005 Image store: record where each image file lives.
-- Backlog P0-4, chunk 5. Decision log, 14 Dec 2026: marketplace display images
-- stay on Cloudinary; collected and training originals go to Supabase Storage.
-- Each image row records its store and its path within that store.
--
-- For images copied from the old Prisma database, store is 'cloudinary' and
-- storage_path holds the image's current full Cloudinary URL.
--
-- No default: every new image row must say where it lives. The column is added
-- NOT NULL, so this migration stops with an error if artwork_images already has
-- rows (it is meant to run before the copy script).
--
-- public_artwork_images was created with i.*, which Postgres expands once at
-- creation, so it is recreated here to include the new column (appended last,
-- which CREATE OR REPLACE VIEW allows).
--
-- db/migrate.py runs each file inside one transaction, so files hold no BEGIN/COMMIT.

ALTER TABLE artwork_images
    ADD COLUMN store text NOT NULL CHECK (store IN ('cloudinary', 'supabase'));

CREATE OR REPLACE VIEW public_artwork_images AS
    SELECT i.*
    FROM artwork_images i
    JOIN artworks a ON a.id = i.artwork_id
    WHERE i.usage_rights = 'display' AND a.usage_rights = 'display';
