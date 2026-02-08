# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

Duo is an Express.js backend API for a traditional Chinese calligraphy and paintings platform. It provides endpoints for browsing artworks, artists, masterclasses, and services, with enquiry functionality and AI-powered artwork generation via Hugging Face's Stable Diffusion XL.

Frontend repo: https://github.com/umeshroka/duo-frontend

## Commands

- **Dev server**: `npm run dev` (nodemon with auto-reload, port 3000)
- **Production**: `npm start`
- **Prisma generate**: `npx prisma generate` (after schema changes)
- **Prisma migrate**: `npx prisma migrate dev --name <migration_name>`
- **Prisma studio**: `npx prisma studio` (visual database browser)
- **No test or lint tooling is configured.**

## Architecture

```
server.js              → Express app entry point, middleware setup, route mounting
controllers/           → Route handlers (one file per resource)
middleware/            → verify-token.js (JWT Bearer token verification)
services/             → huggingfaceService.js (AI image generation)
lib/                  → prisma.js (singleton PrismaClient instance)
prisma/schema.prisma  → Database schema (PostgreSQL via Supabase)
```

**Pattern**: Controllers define Express routers with route handlers that use `prisma` from `lib/prisma.js` directly. There is no separate model or repository layer. Services are only used for external API integration (Hugging Face).

## Key Conventions

- **Auth**: JWT tokens (7-day expiry) with `{ payload: { userId, email, firstName, lastName, phoneNumber } }` structure. Protected routes use `verifyToken` middleware; user data is accessed via `req.user`.
- **Database IDs**: All models use UUID primary keys (`@default(uuid())`).
- **Prisma client**: Always import from `lib/prisma.js` (singleton), never instantiate directly.
- **Password hashing**: bcrypt with 12 salt rounds.
- **User deletion**: Uses Prisma transactions to cascade-delete related enquiries and AI artworks before deleting the user.
- **CommonJS modules**: The project uses `require`/`module.exports` throughout (not ES modules).

## Environment Variables

Required in `.env`:
- `DATABASE_URL` — PostgreSQL connection string (pooled, with `?pgbouncer=true`)
- `DIRECT_URL` — PostgreSQL direct connection (used by Prisma for migrations)
- `JWT_SECRET` — Secret for signing JWT tokens
- `HUGGINGFACE_API_KEY` — API key for Stable Diffusion image generation
- `HUGGINGFACE_API_URL` — Hugging Face inference API endpoint

## Database Models

Core entities: User, Artist, Artwork, Editorial, Masterclass, Service, MediaArticle, AiArtwork. Three enquiry models (ArtworkEnquiry, ServiceEnquiry, MasterclassEnquiry) link users to their respective resources. Enums define ArtworkMedium, ArtworkCategory, MountingMethod, ServiceType, and ArtworkType.

## Route Protection

Public routes: auth, artists, artworks, masterclasses, services, editorials.
Protected routes (require JWT): user profile CRUD, all enquiry creation, AI artwork generation (`/playground/generate`).
