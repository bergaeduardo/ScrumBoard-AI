import { betterAuth } from "better-auth"
import { jwt } from "better-auth/plugins"
import { Pool } from "pg"

// docker-compose exposes DATABASE_URL; SQLAlchemy-style DB_URL is for the
// Python API. Support both so the same auth.ts works in every environment.
const dbUrl =
  process.env.DATABASE_URL ??
  (process.env.DB_URL ?? "").replace("postgresql+asyncpg://", "postgresql://")

export const auth = betterAuth({
  database: new Pool({ connectionString: dbUrl }),
  emailAndPassword: { enabled: true },
  secret: process.env.BETTER_AUTH_SECRET,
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
