-- 0006 Keep the old IDs: every id and *_id column becomes text instead of uuid.
-- Backlog P0-4, chunk 7. Decision log, 23 Dec 2026: keep the live database's
-- own IDs (e.g. "1", "CC09") so the copy script can bring them over unchanged
-- and page addresses like /artworks/CC09 keep working. Umesh's trial copy on
-- 23 Dec stopped at the first such ID ("invalid input syntax for type uuid").
--
-- New rows still get an automatic ID: the default is a random UUID written as
-- text, e.g. '6f1c...-...'. Every primary key, foreign key, index and rule
-- stays as it was; only the column type changes.
--
-- Postgres will not change a column's type while a view or a foreign key uses
-- it, so this file:
--   1. drops the three public views and the 14 foreign keys,
--   2. changes each id column from uuid to text (existing values are kept,
--      written out as text),
--   3. puts the foreign keys back with the same names and ON DELETE rules,
--   4. recreates the three public views exactly as before.
--
-- db/migrate.py runs each file inside one transaction, so if any step fails
-- nothing changes.

-- 1. Drop what depends on the id columns.
DROP VIEW public_artworks;
DROP VIEW public_artwork_images;
DROP VIEW public_listings;

ALTER TABLE artworks              DROP CONSTRAINT artworks_artist_id_fkey;
ALTER TABLE artwork_images        DROP CONSTRAINT artwork_images_artwork_id_fkey;
ALTER TABLE sales                 DROP CONSTRAINT sales_artwork_id_fkey;
ALTER TABLE appraisals            DROP CONSTRAINT appraisals_artwork_id_fkey;
ALTER TABLE embeddings            DROP CONSTRAINT embeddings_image_id_fkey;
ALTER TABLE listings              DROP CONSTRAINT listings_artwork_id_fkey;
ALTER TABLE listings              DROP CONSTRAINT listings_seller_id_fkey;
ALTER TABLE artwork_enquiries     DROP CONSTRAINT artwork_enquiries_artwork_id_fkey;
ALTER TABLE artwork_enquiries     DROP CONSTRAINT artwork_enquiries_user_id_fkey;
ALTER TABLE service_enquiries     DROP CONSTRAINT service_enquiries_service_id_fkey;
ALTER TABLE service_enquiries     DROP CONSTRAINT service_enquiries_user_id_fkey;
ALTER TABLE masterclass_enquiries DROP CONSTRAINT masterclass_enquiries_masterclass_id_fkey;
ALTER TABLE masterclass_enquiries DROP CONSTRAINT masterclass_enquiries_user_id_fkey;
ALTER TABLE media_articles        DROP CONSTRAINT media_articles_artist_id_fkey;

-- 2. Change the types. Primary keys: drop the uuid default, change the type,
-- then set a text default so new rows still get an ID automatically.
ALTER TABLE artists ALTER COLUMN id DROP DEFAULT,
    ALTER COLUMN id TYPE text USING id::text,
    ALTER COLUMN id SET DEFAULT gen_random_uuid()::text;
ALTER TABLE artworks ALTER COLUMN id DROP DEFAULT,
    ALTER COLUMN id TYPE text USING id::text,
    ALTER COLUMN id SET DEFAULT gen_random_uuid()::text,
    ALTER COLUMN artist_id TYPE text USING artist_id::text;
ALTER TABLE artwork_images ALTER COLUMN id DROP DEFAULT,
    ALTER COLUMN id TYPE text USING id::text,
    ALTER COLUMN id SET DEFAULT gen_random_uuid()::text,
    ALTER COLUMN artwork_id TYPE text USING artwork_id::text;
ALTER TABLE sales ALTER COLUMN id DROP DEFAULT,
    ALTER COLUMN id TYPE text USING id::text,
    ALTER COLUMN id SET DEFAULT gen_random_uuid()::text,
    ALTER COLUMN artwork_id TYPE text USING artwork_id::text;
ALTER TABLE appraisals ALTER COLUMN id DROP DEFAULT,
    ALTER COLUMN id TYPE text USING id::text,
    ALTER COLUMN id SET DEFAULT gen_random_uuid()::text,
    ALTER COLUMN artwork_id TYPE text USING artwork_id::text;
ALTER TABLE embeddings ALTER COLUMN id DROP DEFAULT,
    ALTER COLUMN id TYPE text USING id::text,
    ALTER COLUMN id SET DEFAULT gen_random_uuid()::text,
    ALTER COLUMN image_id TYPE text USING image_id::text;
ALTER TABLE users ALTER COLUMN id DROP DEFAULT,
    ALTER COLUMN id TYPE text USING id::text,
    ALTER COLUMN id SET DEFAULT gen_random_uuid()::text;
ALTER TABLE sellers ALTER COLUMN id DROP DEFAULT,
    ALTER COLUMN id TYPE text USING id::text,
    ALTER COLUMN id SET DEFAULT gen_random_uuid()::text;
ALTER TABLE listings ALTER COLUMN id DROP DEFAULT,
    ALTER COLUMN id TYPE text USING id::text,
    ALTER COLUMN id SET DEFAULT gen_random_uuid()::text,
    ALTER COLUMN artwork_id TYPE text USING artwork_id::text,
    ALTER COLUMN seller_id TYPE text USING seller_id::text;
ALTER TABLE artwork_enquiries ALTER COLUMN id DROP DEFAULT,
    ALTER COLUMN id TYPE text USING id::text,
    ALTER COLUMN id SET DEFAULT gen_random_uuid()::text,
    ALTER COLUMN user_id TYPE text USING user_id::text,
    ALTER COLUMN artwork_id TYPE text USING artwork_id::text;
ALTER TABLE service_enquiries ALTER COLUMN id DROP DEFAULT,
    ALTER COLUMN id TYPE text USING id::text,
    ALTER COLUMN id SET DEFAULT gen_random_uuid()::text,
    ALTER COLUMN user_id TYPE text USING user_id::text,
    ALTER COLUMN service_id TYPE text USING service_id::text;
ALTER TABLE masterclass_enquiries ALTER COLUMN id DROP DEFAULT,
    ALTER COLUMN id TYPE text USING id::text,
    ALTER COLUMN id SET DEFAULT gen_random_uuid()::text,
    ALTER COLUMN user_id TYPE text USING user_id::text,
    ALTER COLUMN masterclass_id TYPE text USING masterclass_id::text;
ALTER TABLE editorials ALTER COLUMN id DROP DEFAULT,
    ALTER COLUMN id TYPE text USING id::text,
    ALTER COLUMN id SET DEFAULT gen_random_uuid()::text;
ALTER TABLE masterclasses ALTER COLUMN id DROP DEFAULT,
    ALTER COLUMN id TYPE text USING id::text,
    ALTER COLUMN id SET DEFAULT gen_random_uuid()::text;
ALTER TABLE services ALTER COLUMN id DROP DEFAULT,
    ALTER COLUMN id TYPE text USING id::text,
    ALTER COLUMN id SET DEFAULT gen_random_uuid()::text;
ALTER TABLE media_articles ALTER COLUMN id DROP DEFAULT,
    ALTER COLUMN id TYPE text USING id::text,
    ALTER COLUMN id SET DEFAULT gen_random_uuid()::text,
    ALTER COLUMN artist_id TYPE text USING artist_id::text;

-- 3. Put the foreign keys back, same names and rules as before.
ALTER TABLE artworks ADD CONSTRAINT artworks_artist_id_fkey
    FOREIGN KEY (artist_id) REFERENCES artists(id) ON DELETE RESTRICT;
ALTER TABLE artwork_images ADD CONSTRAINT artwork_images_artwork_id_fkey
    FOREIGN KEY (artwork_id) REFERENCES artworks(id) ON DELETE CASCADE;
ALTER TABLE sales ADD CONSTRAINT sales_artwork_id_fkey
    FOREIGN KEY (artwork_id) REFERENCES artworks(id) ON DELETE RESTRICT;
ALTER TABLE appraisals ADD CONSTRAINT appraisals_artwork_id_fkey
    FOREIGN KEY (artwork_id) REFERENCES artworks(id) ON DELETE RESTRICT;
ALTER TABLE embeddings ADD CONSTRAINT embeddings_image_id_fkey
    FOREIGN KEY (image_id) REFERENCES artwork_images(id) ON DELETE CASCADE;
ALTER TABLE listings ADD CONSTRAINT listings_artwork_id_fkey
    FOREIGN KEY (artwork_id) REFERENCES artworks(id) ON DELETE RESTRICT;
ALTER TABLE listings ADD CONSTRAINT listings_seller_id_fkey
    FOREIGN KEY (seller_id) REFERENCES sellers(id) ON DELETE RESTRICT;
ALTER TABLE artwork_enquiries ADD CONSTRAINT artwork_enquiries_artwork_id_fkey
    FOREIGN KEY (artwork_id) REFERENCES artworks(id) ON DELETE RESTRICT;
ALTER TABLE artwork_enquiries ADD CONSTRAINT artwork_enquiries_user_id_fkey
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE RESTRICT;
ALTER TABLE service_enquiries ADD CONSTRAINT service_enquiries_service_id_fkey
    FOREIGN KEY (service_id) REFERENCES services(id) ON DELETE RESTRICT;
ALTER TABLE service_enquiries ADD CONSTRAINT service_enquiries_user_id_fkey
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE RESTRICT;
ALTER TABLE masterclass_enquiries ADD CONSTRAINT masterclass_enquiries_masterclass_id_fkey
    FOREIGN KEY (masterclass_id) REFERENCES masterclasses(id) ON DELETE RESTRICT;
ALTER TABLE masterclass_enquiries ADD CONSTRAINT masterclass_enquiries_user_id_fkey
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE RESTRICT;
ALTER TABLE media_articles ADD CONSTRAINT media_articles_artist_id_fkey
    FOREIGN KEY (artist_id) REFERENCES artists(id) ON DELETE RESTRICT;

-- 4. Recreate the public views exactly as 0001, 0003 and 0005 left them.
CREATE VIEW public_artworks AS
    SELECT * FROM artworks WHERE usage_rights = 'display';

CREATE VIEW public_artwork_images AS
    SELECT i.*
    FROM artwork_images i
    JOIN artworks a ON a.id = i.artwork_id
    WHERE i.usage_rights = 'display' AND a.usage_rights = 'display';

CREATE VIEW public_listings AS
    SELECT l.id, l.artwork_id, l.seller_id, l.asking_price, l.currency, l.status,
           l.created_at, l.updated_at
    FROM listings l
    JOIN artworks a ON a.id = l.artwork_id
    WHERE a.usage_rights = 'display';
