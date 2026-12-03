-- Better Auth 1.7.x schema — emailAndPassword + jwt plugin
-- Replaces deprecated @better-auth/cli migrate.
-- All camelCase column names are quoted as required by PostgreSQL.

CREATE TABLE IF NOT EXISTS "user" (
    id              TEXT      NOT NULL PRIMARY KEY,
    name            TEXT      NOT NULL,
    email           TEXT      NOT NULL UNIQUE,
    "emailVerified" BOOLEAN   NOT NULL DEFAULT FALSE,
    image           TEXT,
    "createdAt"     TIMESTAMP NOT NULL DEFAULT NOW(),
    "updatedAt"     TIMESTAMP NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS "session" (
    id          TEXT      NOT NULL PRIMARY KEY,
    "expiresAt" TIMESTAMP NOT NULL,
    token       TEXT      NOT NULL UNIQUE,
    "createdAt" TIMESTAMP NOT NULL DEFAULT NOW(),
    "updatedAt" TIMESTAMP NOT NULL DEFAULT NOW(),
    "ipAddress" TEXT,
    "userAgent" TEXT,
    "userId"    TEXT      NOT NULL REFERENCES "user"(id) ON DELETE CASCADE ON UPDATE CASCADE
);

CREATE TABLE IF NOT EXISTS "account" (
    id                      TEXT      NOT NULL PRIMARY KEY,
    "accountId"             TEXT      NOT NULL,
    "providerId"            TEXT      NOT NULL,
    "userId"                TEXT      NOT NULL REFERENCES "user"(id) ON DELETE CASCADE ON UPDATE CASCADE,
    "accessToken"           TEXT,
    "refreshToken"          TEXT,
    "idToken"               TEXT,
    "accessTokenExpiresAt"  TIMESTAMP,
    "refreshTokenExpiresAt" TIMESTAMP,
    scope                   TEXT,
    password                TEXT,
    "createdAt"             TIMESTAMP NOT NULL DEFAULT NOW(),
    "updatedAt"             TIMESTAMP NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS "verification" (
    id          TEXT      NOT NULL PRIMARY KEY,
    identifier  TEXT      NOT NULL,
    value       TEXT      NOT NULL,
    "expiresAt" TIMESTAMP NOT NULL,
    "createdAt" TIMESTAMP,
    "updatedAt" TIMESTAMP
);

-- jwt plugin
CREATE TABLE IF NOT EXISTS "jwks" (
    id          TEXT      NOT NULL PRIMARY KEY,
    "publicKey" TEXT      NOT NULL,
    "privateKey" TEXT     NOT NULL,
    "createdAt" TIMESTAMP NOT NULL DEFAULT NOW(),
    "expiresAt" TIMESTAMP,
    alg         TEXT,
    crv         TEXT
);
