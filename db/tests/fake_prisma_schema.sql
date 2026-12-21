-- A stand-in for today's Prisma database, used only by test_copy_from_prisma.py.
-- Written by hand from prisma/schema.prisma using Prisma's default naming:
-- quoted model names as table names, camelCase column names, text ids,
-- timestamp(3) without time zone (Prisma stores UTC), Postgres enums.
-- It has not been compared with the real production database.

CREATE TYPE "ArtworkMedium" AS ENUM ('Paper', 'Silk', 'Redpaper');
CREATE TYPE "ArtworkCategory" AS ENUM ('Painting', 'Calligraphy');
CREATE TYPE "MountingMethod" AS ENUM ('Scroll', 'Frame', 'Board', 'Unmounted');
CREATE TYPE "ServiceType" AS ENUM (
    'Commission', 'Consultation', 'Authentication', 'Appraisal', 'Restoration');

CREATE TABLE "User" (
    "id" text PRIMARY KEY, "email" text NOT NULL UNIQUE, "hashedPassword" text NOT NULL,
    "firstName" text, "lastName" text, "phoneNumber" text,
    "createdAt" timestamp(3) NOT NULL DEFAULT CURRENT_TIMESTAMP);

CREATE TABLE "Artist" (
    "id" text PRIMARY KEY, "name" text NOT NULL, "bio" text NOT NULL, "about" text NOT NULL,
    "nationality" text NOT NULL, "birthYear" integer, "deathYear" integer,
    "isFeatured" boolean NOT NULL DEFAULT false,
    "createdAt" timestamp(3) NOT NULL DEFAULT CURRENT_TIMESTAMP);

CREATE TABLE "MediaArticle" (
    "id" text PRIMARY KEY, "title" text, "source" text, "url" text, "imageUrl" text,
    "content" text, "date" timestamp(3), "artistId" text NOT NULL REFERENCES "Artist"("id"),
    "createdAt" timestamp(3) NOT NULL DEFAULT CURRENT_TIMESTAMP);

CREATE TABLE "Artwork" (
    "id" text PRIMARY KEY, "title" text NOT NULL, "description" text, "longDescription" text,
    "imageUrl" text NOT NULL, "medium" "ArtworkMedium", "category" "ArtworkCategory",
    "mounting" "MountingMethod", "heightCm" double precision, "widthCm" double precision,
    "year" integer, "price" double precision, "isFeatured" boolean NOT NULL DEFAULT false,
    "createdAt" timestamp(3) NOT NULL DEFAULT CURRENT_TIMESTAMP,
    "artistId" text NOT NULL REFERENCES "Artist"("id"), "additionalTags" text[]);

CREATE TABLE "Editorial" (
    "id" text PRIMARY KEY, "title" text NOT NULL, "content" text NOT NULL,
    "imageUrl" text NOT NULL, "author" text NOT NULL,
    "publishedAt" timestamp(3) NOT NULL DEFAULT CURRENT_TIMESTAMP,
    "createdAt" timestamp(3) NOT NULL DEFAULT CURRENT_TIMESTAMP, "tags" text[]);

CREATE TABLE "Masterclass" (
    "id" text PRIMARY KEY, "title" text NOT NULL, "description" text NOT NULL, "imageUrl" text,
    "createdAt" timestamp(3) NOT NULL DEFAULT CURRENT_TIMESTAMP);

CREATE TABLE "Service" (
    "id" text PRIMARY KEY, "title" text NOT NULL, "description" text NOT NULL, "imageUrl" text,
    "type" "ServiceType" NOT NULL, "createdAt" timestamp(3) NOT NULL DEFAULT CURRENT_TIMESTAMP);

CREATE TABLE "ArtworkEnquiry" (
    "id" text PRIMARY KEY, "userId" text NOT NULL REFERENCES "User"("id"),
    "subject" text NOT NULL, "message" text NOT NULL,
    "artworkId" text NOT NULL REFERENCES "Artwork"("id"),
    "createdAt" timestamp(3) NOT NULL DEFAULT CURRENT_TIMESTAMP, "updatedAt" timestamp(3) NOT NULL);

CREATE TABLE "ServiceEnquiry" (
    "id" text PRIMARY KEY, "userId" text NOT NULL REFERENCES "User"("id"),
    "subject" text NOT NULL, "message" text NOT NULL,
    "serviceId" text NOT NULL REFERENCES "Service"("id"),
    "createdAt" timestamp(3) NOT NULL DEFAULT CURRENT_TIMESTAMP, "updatedAt" timestamp(3) NOT NULL);

CREATE TABLE "MasterclassEnquiry" (
    "id" text PRIMARY KEY, "userId" text NOT NULL REFERENCES "User"("id"),
    "subject" text NOT NULL, "message" text NOT NULL,
    "masterclassId" text NOT NULL REFERENCES "Masterclass"("id"), "selectedType" text NOT NULL,
    "createdAt" timestamp(3) NOT NULL DEFAULT CURRENT_TIMESTAMP, "updatedAt" timestamp(3) NOT NULL);
