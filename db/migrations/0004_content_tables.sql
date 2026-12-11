-- 0004 Content tables: editorials, masterclasses, services, media_articles.
-- Backlog P0-4, chunk 4. Carries over the other tables the current Express API
-- serves, as today (today's Prisma fields in snake_case), so the FastAPI port
-- (P0-6) can serve the same responses.
--
-- Also adds the service_enquiries.service_id and
-- masterclass_enquiries.masterclass_id foreign keys that chunk 3 deferred.
--
-- Prisma enums become text with a CHECK listing today's values, so the database
-- keeps the guarantee Prisma gave. updated_at is not added where Prisma had none.
--
-- media_articles.source is the publication's name, as today; it is not the
-- data-rights source column carried by artworks and artwork_images.
--
-- No public views change: none of these tables hold catalogue artworks or
-- artwork images.
--
-- db/migrate.py runs each file inside one transaction, so files hold no BEGIN/COMMIT.

CREATE TABLE editorials (
    id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    title               text        NOT NULL,
    content             text        NOT NULL,
    image_url           text        NOT NULL,
    author              text        NOT NULL,
    tags                text[]      NOT NULL DEFAULT '{}',
    published_at        timestamptz NOT NULL DEFAULT now(),
    created_at          timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE masterclasses (
    id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    title               text        NOT NULL,
    description         text        NOT NULL,
    image_url           text,
    created_at          timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE services (
    id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    title               text        NOT NULL,
    description         text        NOT NULL,
    image_url           text,
    type                text        NOT NULL CHECK (type IN (
        'Commission', 'Consultation', 'Authentication', 'Appraisal', 'Restoration')),
    created_at          timestamptz NOT NULL DEFAULT now()
);

-- Press coverage of an artist.
CREATE TABLE media_articles (
    id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    artist_id           uuid        NOT NULL REFERENCES artists(id) ON DELETE RESTRICT,
    title               text,
    source              text,       -- publication name, as today
    url                 text,
    image_url           text,
    content             text,
    date                timestamptz,
    created_at          timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX media_articles_artist_id_idx ON media_articles (artist_id);
CREATE INDEX editorials_published_at_idx ON editorials (published_at);

-- Foreign keys deferred from 0003.
ALTER TABLE service_enquiries
    ADD CONSTRAINT service_enquiries_service_id_fkey
    FOREIGN KEY (service_id) REFERENCES services(id) ON DELETE RESTRICT;

ALTER TABLE masterclass_enquiries
    ADD CONSTRAINT masterclass_enquiries_masterclass_id_fkey
    FOREIGN KEY (masterclass_id) REFERENCES masterclasses(id) ON DELETE RESTRICT;
