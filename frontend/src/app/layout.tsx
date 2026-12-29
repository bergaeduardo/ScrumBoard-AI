import type { Metadata } from "next"
import "./globals.css"
import { Navbar } from "./Navbar"

export const metadata: Metadata = {
  title: "ScrumBoard-AI",
  description: "AI-powered Scrum board for autonomous development teams",
}

// Aplica el tema guardado antes del primer paint — sin esto, con el OS en modo
// oscuro y el usuario con "Claro" fijado, se vería un frame de fondo oscuro hasta
// que React hidrata. Script clásico (no type="module", no defer) a propósito:
// debe ejecutarse de forma síncrona, en orden, justo después del <meta>.
const THEME_BOOTSTRAP_SCRIPT = `
(function () {
  try {
    var t = localStorage.getItem("theme") || "system";
    var root = document.documentElement;
    if (t === "light" || t === "dark") { root.setAttribute("data-theme", t); }
    var meta = document.querySelector('meta[name="color-scheme"]');
    if (meta) { meta.setAttribute("content", t === "system" ? "light dark" : t); }
  } catch (e) {}
})();
`

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="es" suppressHydrationWarning>
      <head>
        <meta name="color-scheme" content="light dark" />
        <script dangerouslySetInnerHTML={{ __html: THEME_BOOTSTRAP_SCRIPT }} />
      </head>
      <body>
        <Navbar />
        {children}
      </body>
    </html>
  )
}
