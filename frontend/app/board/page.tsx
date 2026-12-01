import { KanbanBoard } from "@/src/components/kanban/KanbanBoard"

const API = process.env.API_URL ?? "http://api:8000"

async function getFirstBoardId(): Promise<number> {
  try {
    const res = await fetch(`${API}/boards`, { cache: "no-store" })
    const boards: { id: number }[] = await res.json()
    return boards[0]?.id ?? 1
  } catch {
    return 1
  }
}

export default async function BoardPage() {
  const boardId = await getFirstBoardId()
  return (
    <main style={{ padding: "24px" }}>
      <h1 style={{ marginBottom: "24px", fontSize: "20px", fontWeight: 700 }}>Kanban Board</h1>
      <KanbanBoard boardId={boardId} />
    </main>
  )
}
