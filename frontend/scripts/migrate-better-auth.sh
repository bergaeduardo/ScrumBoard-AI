#!/bin/bash
# Aplica la migración de Better Auth (tabla jwks)
# Uso: DATABASE_URL=postgresql://... bash scripts/migrate-better-auth.sh
npx @better-auth/cli migrate --database-url "${DATABASE_URL}"
