import type { Metadata } from "next"
import "./globals.css"
import { Navbar } from "./Navbar"

export const metadata: Metadata = {
  title: "ScrumBoard-AI",
  description: "AI-powered Scrum board for autonomous development teams",
}

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <head>
        <meta name="color-scheme" content="light dark" />
      </head>
      <body>
        <Navbar />
        {children}
      </body>
    </html>
  )
}
