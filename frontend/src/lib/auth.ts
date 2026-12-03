import { betterAuth } from "better-auth"
import { jwt } from "better-auth/plugins"
import { Pool } from "pg"

const dbUrl = (process.env.DB_URL ?? "").replace(
  "postgresql+asyncpg://",
  "postgresql://",
)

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
