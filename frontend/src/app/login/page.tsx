"use client"

import { useState, type FormEvent } from "react"
import { authClient } from "@/src/lib/auth-client"
import { dict } from "@/src/lib/i18n"

export default function LoginPage() {
  const [email, setEmail] = useState("")
  const [password, setPassword] = useState("")
  const [showPassword, setShowPassword] = useState(false)
  const [error, setError] = useState("")
  const [submitting, setSubmitting] = useState(false)

  async function handleSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault()
    setError("")
    setSubmitting(true)
    const result = await authClient.signIn.email({ email, password })
    if (result.error) {
      setError(result.error.message ?? dict.login.failed)
      setSubmitting(false)
      return
    }
    window.location.href = "/board"
  }

  return (
    <main className="login-page">
      <div className="login-card">
        <div className="login-brand" aria-hidden="true">
          <span className="login-brand-mark">S</span>
          ScrumBoard-AI
        </div>
        <h1 className="login-heading">{dict.login.heading}</h1>
        <p className="login-subtitle">{dict.login.subtitle}</p>
        <form onSubmit={handleSubmit}>
          <div className="form-group">
            <label className="form-label" htmlFor="email">
              {dict.login.emailLabel}
            </label>
            <input
              className="form-input"
              id="email"
              name="email"
              type="email"
              autoComplete="username"
              autoCorrect="off"
              autoCapitalize="none"
              spellCheck="false"
              enterKeyHint="next"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
            />
          </div>
          <div className="form-group">
            <label className="form-label" htmlFor="current-password">
              {dict.login.passwordLabel}
            </label>
            <div className="login-password-wrap">
              <input
                className="form-input"
                id="current-password"
                name="password"
                type={showPassword ? "text" : "password"}
                autoComplete="current-password"
                enterKeyHint="done"
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
              />
              <button
                type="button"
                className="login-password-toggle"
                aria-pressed={showPassword}
                onClick={() => setShowPassword((v) => !v)}
              >
                {showPassword ? dict.login.hidePassword : dict.login.showPassword}
              </button>
            </div>
          </div>
          {error && (
            <p className="login-error" role="alert">
              {error}
            </p>
          )}
          <button type="submit" className="btn btn-primary login-submit" disabled={submitting}>
            {submitting ? dict.login.submitting : dict.login.submit}
          </button>
        </form>
      </div>
    </main>
  )
}
