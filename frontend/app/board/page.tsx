import { KanbanBoard } from "@/src/components/kanban/KanbanBoard"

export default function BoardPage() {
  return (
    <main style={{ padding: "24px" }}>
      <h1 style={{ marginBottom: "24px", fontSize: "20px", fontWeight: 700 }}>Kanban Board</h1>
      <KanbanBoard />
    </main>
  )
}
