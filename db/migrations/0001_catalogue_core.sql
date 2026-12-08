-- 0001 Catalogue core: artists, artworks, artwork_images.
-- Backlog P0-4, chunk 1. Follows "Draft data model" in the Myagdi Art HQ doc.
--
-- One catalogue of every known work, any source. The marketplace is a layer on
-- top (listings, chunk 3), so prices do not live here.
--
-- Columns kept from the current Prisma models (about, is_featured, description,
-- long_description, category, mounting, tags) exist so the FastAPI port (P0-6)
-- can serve the same responses as today.
--
-- Labels such as attribution or quality are never set by agents; the
-- verification_status column only records where a row is in the review process.
--
-- db/migrate.py runs each file inside one transaction, so files hold no BEGIN/COMMIT.

CREATE TABLE artists (
    id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    name_en             text,
    name_zh             text,
    art_names           text[]      NOT NULL DEFAULT '{}',  -- 號 and other names
    birth_year          integer,
    death_year          integer,
    nationality         text,
    roles_memberships   jsonb       NOT NULL DEFAULT '[]',
    exhibitions         jsonb       NOT NULL DEFAULT '[]',
    museum_holdings     jsonb       NOT NULL DEFAULT '[]',
    bio                 text,
    about               text,
    is_featured         boolean     NOT NULL DEFAULT false,
    created_at          timestamptz NOT NULL DEFAULT now(),
    updated_at          timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT artists_has_name CHECK (name_en IS NOT NULL OR name_zh IS NOT NULL),
    CONSTRAINT artists_years_ordered CHECK (
        birth_year IS NULL OR death_year IS NULL OR birth_year <= death_year)
);

CREATE TABLE artworks (
    id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    artist_id           uuid REFERENCES artists(id) ON DELETE RESTRICT,  -- null = artist unknown
    title_en            text,
    title_zh            text,
    -- 篆 seal, 隸 clerical, 楷 regular, 行 running, 草 cursive
    script              text CHECK (script IN ('seal', 'clerical', 'regular', 'running', 'cursive')),
    format              text,            -- scroll, couplet, fan, album, ...
    medium              text,
    category            text,            -- as today: Painting / Calligraphy
    mounting            text,            -- as today: Scroll / Frame / Board / Unmounted
    height_cm           numeric(7, 2) CHECK (height_cm > 0),
    width_cm            numeric(7, 2) CHECK (width_cm > 0),
    year                integer,
    inscription_text    text,
    dedication          text,
    seal_count          integer CHECK (seal_count >= 0),
    condition           text,
    description         text,
    long_description    text,
    tags                text[]      NOT NULL DEFAULT '{}',
    is_featured         boolean     NOT NULL DEFAULT false,
    source              text        NOT NULL,  -- e.g. marketplace, museum name, auction house
    source_url          text,
    usage_rights        text        NOT NULL CHECK (usage_rights IN ('display', 'training_only')),
    verification_status text        NOT NULL DEFAULT 'unverified'
        CHECK (verification_status IN ('unverified', 'proposed', 'expert_confirmed', 'expert_rejected')),
    created_at          timestamptz NOT NULL DEFAULT now(),
    updated_at          timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT artworks_has_title CHECK (title_en IS NOT NULL OR title_zh IS NOT NULL)
);

CREATE INDEX artworks_artist_id_idx ON artworks (artist_id);
CREATE INDEX artworks_usage_rights_idx ON artworks (usage_rights);

CREATE TABLE artwork_images (
    id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    artwork_id          uuid        NOT NULL REFERENCES artworks(id) ON DELETE CASCADE,
    kind                text        NOT NULL
        CHECK (kind IN ('full', 'detail', 'seal', 'inscription', 'back', 'raking_light')),
    storage_path        text        NOT NULL,  -- storage key or, for migrated rows, the old image URL
    width_px            integer CHECK (width_px > 0),
    height_px           integer CHECK (height_px > 0),
    perceptual_hash     text,
    is_primary          boolean     NOT NULL DEFAULT false,
    source              text        NOT NULL,
    source_url          text,
    usage_rights        text        NOT NULL CHECK (usage_rights IN ('display', 'training_only')),
    created_at          timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX artwork_images_artwork_id_idx ON artwork_images (artwork_id);
CREATE INDEX artwork_images_perceptual_hash_idx ON artwork_images (perceptual_hash);
-- At most one primary image per work (the one the marketplace shows first).
CREATE UNIQUE INDEX artwork_images_one_primary_idx ON artwork_images (artwork_id) WHERE is_primary;

-- Rows the public API may serve: only works and images cleared for display.
-- A training_only work never appears, and neither do its images.
CREATE VIEW public_artworks AS
    SELECT * FROM artworks WHERE usage_rights = 'display';

CREATE VIEW public_artwork_images AS
    SELECT i.*
    FROM artwork_images i
    JOIN artworks a ON a.id = i.artwork_id
    WHERE i.usage_rights = 'display' AND a.usage_rights = 'display';
