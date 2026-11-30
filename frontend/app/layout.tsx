export default function RootLayout({
  children,
}: {
  children: React.ReactNode
}) {
  return (
    <html lang="en">
      <body>
        <nav style={{
          display: "flex", alignItems: "center", gap: "16px",
          padding: "10px 24px", background: "#1e293b", color: "white",
          fontSize: "14px", fontWeight: 500,
        }}>
          <span style={{ fontWeight: 700, fontSize: "16px", marginRight: "8px" }}>ScrumBoard-AI</span>
          <a href="/board" style={navLink}>Board</a>
          <a href="/sprints" style={navLink}>Sprints</a>
          <a href="/agents" style={navLink}>Agents</a>
          <a href="/admin" style={navLink}>Admin</a>
        </nav>
        {children}
      </body>
    </html>
  )
}

const navLink: React.CSSProperties = {
  color: "#94a3b8",
  textDecoration: "none",
  padding: "4px 8px",
  borderRadius: "4px",
}
