-- 0007 Number of pieces: how many separate pieces make up one work.
-- Backlog P0-4, chunk 8. Decision log, 28 Dec 2026: sizes are real cm, height x
-- width, artwork only without the mounting. A couplet (a pair of scrolls) is
-- recorded per scroll plus a number of pieces, e.g. 136 x 33 cm, 2 pieces.
--
-- So height_cm and width_cm always mean the size of ONE piece. Rows already in
-- the table, and new rows that do not say, get 1.
--
-- public_artworks was created with SELECT *, which Postgres expands once at
-- creation, so it is recreated here to include the new column (appended last,
-- which CREATE OR REPLACE VIEW allows). The other two public views show images
-- and listings, not artwork columns, so they stay as they are.
--
-- db/migrate.py runs each file inside one transaction, so files hold no BEGIN/COMMIT.

ALTER TABLE artworks
    ADD COLUMN pieces integer NOT NULL DEFAULT 1 CHECK (pieces >= 1);

COMMENT ON COLUMN artworks.pieces IS 'Number of pieces in the work, e.g. 2 for a couplet';
COMMENT ON COLUMN artworks.height_cm IS 'Height of one piece in cm, without the mounting';
COMMENT ON COLUMN artworks.width_cm IS 'Width of one piece in cm, without the mounting';

CREATE OR REPLACE VIEW public_artworks AS
    SELECT * FROM artworks WHERE usage_rights = 'display';
