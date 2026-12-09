-- 0003 Marketplace layer: users, sellers, listings and the three enquiry tables.
-- Backlog P0-4, chunk 3. Follows "Draft data model" in the Myagdi Art HQ doc.
--
-- The marketplace sits on top of the catalogue: a listing offers one artworks
-- row for sale. Asking prices live here, not on artworks.
--
-- users and the enquiry tables keep today's Prisma fields (snake_case) so the
-- FastAPI port (P0-6) can serve the same responses. hashed_password holds the
-- existing bcrypt hashes unchanged, so current passwords stay valid.
--
-- service_enquiries.service_id and masterclass_enquiries.masterclass_id get
-- their foreign keys in chunk 4, which creates the services and masterclasses
-- tables.
--
-- New view: public_listings (explicit columns; only works cleared for display).
-- No artworks or artwork_images columns change, so the 0001 views stay as they are.
--
-- db/migrate.py runs each file inside one transaction, so files hold no BEGIN/COMMIT.

CREATE TABLE users (
    id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    email               text        NOT NULL UNIQUE,
    hashed_password     text        NOT NULL,  -- bcrypt hash, as today
    first_name          text,
    last_name           text,
    phone_number        text,
    created_at          timestamptz NOT NULL DEFAULT now()
);

-- Shops and dealers who list works.
CREATE TABLE sellers (
    id                     uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    name                   text        NOT NULL,
    contact                text,
    data_rights_agreed     boolean     NOT NULL DEFAULT false,
    data_rights_agreed_on  date,
    created_at             timestamptz NOT NULL DEFAULT now(),
    updated_at             timestamptz NOT NULL DEFAULT now(),
    -- A date exactly when the seller agreed.
    CONSTRAINT sellers_agreement_dated CHECK (
        data_rights_agreed = (data_rights_agreed_on IS NOT NULL))
);

CREATE TABLE listings (
    id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    artwork_id          uuid        NOT NULL REFERENCES artworks(id) ON DELETE RESTRICT,
    seller_id           uuid        NOT NULL REFERENCES sellers(id) ON DELETE RESTRICT,
    asking_price        numeric(14, 2) CHECK (asking_price >= 0),  -- null = price on request
    currency            char(3) CHECK (currency ~ '^[A-Z]{3}$'),     -- ISO 4217
    status              text        NOT NULL DEFAULT 'active'
        CHECK (status IN ('active', 'reserved', 'sold', 'withdrawn')),
    created_at          timestamptz NOT NULL DEFAULT now(),
    updated_at          timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT listings_price_has_currency CHECK (asking_price IS NULL OR currency IS NOT NULL)
);

CREATE INDEX listings_artwork_id_idx ON listings (artwork_id);
CREATE INDEX listings_seller_id_idx ON listings (seller_id);
-- A work is on offer at most once at a time.
CREATE UNIQUE INDEX listings_one_open_per_artwork_idx
    ON listings (artwork_id) WHERE status IN ('active', 'reserved');

-- Enquiries, as today.
CREATE TABLE artwork_enquiries (
    id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id             uuid        NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    artwork_id          uuid        NOT NULL REFERENCES artworks(id) ON DELETE RESTRICT,
    subject             text        NOT NULL,
    message             text        NOT NULL,
    created_at          timestamptz NOT NULL DEFAULT now(),
    updated_at          timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE service_enquiries (
    id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id             uuid        NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    service_id          uuid        NOT NULL,  -- foreign key added in chunk 4
    subject             text        NOT NULL,
    message             text        NOT NULL,
    created_at          timestamptz NOT NULL DEFAULT now(),
    updated_at          timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE masterclass_enquiries (
    id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id             uuid        NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    masterclass_id      uuid        NOT NULL,  -- foreign key added in chunk 4
    subject             text        NOT NULL,
    message             text        NOT NULL,
    selected_type       text        NOT NULL,
    created_at          timestamptz NOT NULL DEFAULT now(),
    updated_at          timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX artwork_enquiries_user_id_idx ON artwork_enquiries (user_id);
CREATE INDEX artwork_enquiries_artwork_id_idx ON artwork_enquiries (artwork_id);
CREATE INDEX service_enquiries_user_id_idx ON service_enquiries (user_id);
CREATE INDEX service_enquiries_service_id_idx ON service_enquiries (service_id);
CREATE INDEX masterclass_enquiries_user_id_idx ON masterclass_enquiries (user_id);
CREATE INDEX masterclass_enquiries_masterclass_id_idx ON masterclass_enquiries (masterclass_id);

-- Listings the public API may serve: only for works cleared for display.
-- Explicit columns, so later columns are not exposed by accident.
CREATE VIEW public_listings AS
    SELECT l.id, l.artwork_id, l.seller_id, l.asking_price, l.currency, l.status,
           l.created_at, l.updated_at
    FROM listings l
    JOIN artworks a ON a.id = l.artwork_id
    WHERE a.usage_rights = 'display';
