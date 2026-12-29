"use client"

import { useState, type FormEvent } from "react"
import { createAuthClient } from "better-auth/react"
import { dict } from "@/src/lib/i18n"

const authClient = createAuthClient()

export default function LoginPage() {
  const [email, setEmail] = useState("")
  const [password, setPassword] = useState("")
  const [error, setError] = useState("")

  async function handleSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault()
    setError("")
    const result = await authClient.signIn.email({ email, password })
    if (result.error) {
      setError(result.error.message ?? dict.login.failed)
      return
    }
    window.location.href = "/board"
  }

  return (
    <main>
      <h1>{dict.login.heading}</h1>
      <form onSubmit={handleSubmit}>
        <div>
          <label htmlFor="email">{dict.login.emailLabel}</label>
          <input
            id="email"
            name="email"
            type="email"
            autoComplete="username"
            spellCheck="false"
            required
            value={email}
            onChange={(e) => setEmail(e.target.value)}
          />
        </div>
        <div>
          <label htmlFor="current-password">{dict.login.passwordLabel}</label>
          <input
            id="current-password"
            name="password"
            type="password"
            autoComplete="current-password"
            required
            value={password}
            onChange={(e) => setPassword(e.target.value)}
          />
        </div>
        {error && <p role="alert">{error}</p>}
        <button type="submit">{dict.login.submit}</button>
      </form>
    </main>
  )
}
