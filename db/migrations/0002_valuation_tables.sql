-- 0002 Valuation tables: sales, appraisals, embeddings (pgvector).
-- Backlog P0-4, chunk 2. Follows "Draft data model" and the labelling guide in
-- the Myagdi Art HQ doc.
--
-- No columns are added to artworks or artwork_images, so the public views from
-- 0001 (SELECT *) do not need recreating. None of these tables has a public
-- view: the public API does not serve sales, appraisals or embeddings yet.
--
-- Agents never fill expert fields (attribution, value, confidence) on their own
-- judgement; appraisals rows come from Kee Meng Cheng or from a named model
-- version.
--
-- db/migrate.py runs each file inside one transaction, so files hold no BEGIN/COMMIT.

CREATE EXTENSION IF NOT EXISTS vector;

-- Every recorded price for a work: auction results, dealer sales, marketplace sales.
CREATE TABLE sales (
    id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    artwork_id          uuid        NOT NULL REFERENCES artworks(id) ON DELETE RESTRICT,
    venue               text,            -- auction house, gallery or marketplace
    city                text,
    sale_date           date,
    lot_number          text,
    estimate_low        numeric(14, 2) CHECK (estimate_low >= 0),
    estimate_high       numeric(14, 2) CHECK (estimate_high >= 0),
    price               numeric(14, 2) CHECK (price >= 0),  -- null = unsold or undisclosed
    currency            char(3) CHECK (currency ~ '^[A-Z]{3}$'),  -- ISO 4217, as recorded
    premium_included    boolean,         -- null = not stated by the source
    sold                boolean     NOT NULL,
    source              text        NOT NULL,  -- where the record came from
    source_url          text,
    created_at          timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT sales_estimate_ordered CHECK (
        estimate_low IS NULL OR estimate_high IS NULL OR estimate_low <= estimate_high),
    CONSTRAINT sales_amounts_have_currency CHECK (
        currency IS NOT NULL
        OR (price IS NULL AND estimate_low IS NULL AND estimate_high IS NULL))
);

CREATE INDEX sales_artwork_id_idx ON sales (artwork_id);
CREATE INDEX sales_sale_date_idx ON sales (sale_date);

-- Expert and model valuations, one row per appraisal.
CREATE TABLE appraisals (
    id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    artwork_id          uuid        NOT NULL REFERENCES artworks(id) ON DELETE RESTRICT,
    appraiser_kind      text        NOT NULL CHECK (appraiser_kind IN ('expert', 'model')),
    appraiser           text        NOT NULL,  -- person's name or model version
    appraised_on        date        NOT NULL DEFAULT current_date,
    method              text,
    -- Labelling guide: attribution and how sure.
    attribution         text CHECK (attribution IN ('certain', 'probable', 'doubtful', 'copy_or_fake')),
    value_low           numeric(14, 2) CHECK (value_low >= 0),
    value_high          numeric(14, 2) CHECK (value_high >= 0),
    currency            char(3) CHECK (currency ~ '^[A-Z]{3}$'),
    confidence          text CHECK (confidence IN ('high', 'medium', 'low')),
    purpose             text,            -- e.g. sale, insurance, curiosity
    conflict_flag       boolean     NOT NULL DEFAULT false,
    blind_to_model      boolean     NOT NULL DEFAULT false,  -- value given before any model estimate
    notes               text,
    created_at          timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT appraisals_value_ordered CHECK (
        value_low IS NULL OR value_high IS NULL OR value_low <= value_high),
    CONSTRAINT appraisals_values_have_currency CHECK (
        currency IS NOT NULL OR (value_low IS NULL AND value_high IS NULL))
);

CREATE INDEX appraisals_artwork_id_idx ON appraisals (artwork_id);

-- Image vectors. The dimension is left open so several models can coexist;
-- an ANN index needs a fixed dimension, so add one per model (an expression
-- index on vector::vector(n) WHERE model_name = ...) once a model is chosen.
CREATE TABLE embeddings (
    id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    image_id            uuid        NOT NULL REFERENCES artwork_images(id) ON DELETE CASCADE,
    model_name          text        NOT NULL,
    vector              vector      NOT NULL,
    created_at          timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT embeddings_one_per_model UNIQUE (image_id, model_name)
);
