import { SprintDashboard } from "@/src/components/sprint/SprintDashboard"

export default async function SprintPage({
  params,
}: {
  params: Promise<{ id: string }>
}) {
  const { id } = await params
  return <SprintDashboard sprintId={id} />
}
