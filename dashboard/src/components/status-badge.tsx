import { Badge } from "@/components/ui/badge"
import { STATUSES } from "@/lib/types"

// Filled for what needs the owner, outlined for the rest.
export function StatusBadge({ status }: { status: string }) {
  const urgent = status === "needs_owner" || status === "bounced"
  return (
    <Badge variant={urgent ? "default" : "outline"}>
      {STATUSES[status] ?? status}
    </Badge>
  )
}
