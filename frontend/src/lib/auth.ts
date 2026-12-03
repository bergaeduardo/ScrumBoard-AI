import { betterAuth } from "better-auth"
import { jwt } from "better-auth/plugins"
import { Pool } from "pg"

// docker-compose exposes DATABASE_URL; SQLAlchemy-style DB_URL is for the
// Python API. Support both so the same auth.ts works in every environment.
const dbUrl =
  process.env.DATABASE_URL ??
  (process.env.DB_URL ?? "").replace("postgresql+asyncpg://", "postgresql://")

// Better Auth needs an explicit baseURL so post-login redirects resolve
// to the public-facing host, not the internal Docker network hostname.
// BETTER_AUTH_URL takes precedence; fall back to BETTER_AUTH_ISSUER (always set).
const baseURL =
  process.env.BETTER_AUTH_URL ?? process.env.BETTER_AUTH_ISSUER ?? "http://localhost:3000"

const trustedOrigins = process.env.BETTER_AUTH_TRUSTED_ORIGINS
  ? process.env.BETTER_AUTH_TRUSTED_ORIGINS.split(",").map((o) => o.trim())
  : []

export const auth = betterAuth({
  baseURL,
  database: new Pool({ connectionString: dbUrl }),
  emailAndPassword: { enabled: true },
  secret: process.env.BETTER_AUTH_SECRET,
  ...(trustedOrigins.length > 0 && { trustedOrigins }),
  plugins: [
    jwt({
      jwt: {
        issuer: process.env.BETTER_AUTH_ISSUER!,
        audience: process.env.BETTER_AUTH_AUDIENCE!,
      },
    }),
  ],
})

export const signIn = auth.api.signInEmail
export const signOut = auth.api.signOut
export const getSession = auth.api.getSession
