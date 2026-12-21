import { useEffect, useState } from "react"
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table"
import { api } from "@/lib/api"
import { ACTIONS, errorText, formatDate, type InboxEvent } from "@/lib/types"

function outcome({ status, result }: InboxEvent) {
  if (status === "failed") return "Failed, will try again"
  if (status === "gave_up") return "Failed, handed to you"
  if (status === "processing") return "Working on it"
  if (result?.skipped) return "Skipped"
  return ACTIONS[result?.action ?? ""] ?? status
}

export function ActivityPage() {
  const [events, setEvents] = useState<InboxEvent[] | null>(null)
  const [error, setError] = useState("")

  useEffect(() => {
    api<InboxEvent[]>("/events").then(setEvents, (error) =>
      setError(errorText(error))
    )
  }, [])

  if (error) return <p role="alert">{error}</p>
  if (events?.length === 0) {
    return (
      <p className="text-sm text-muted-foreground">
        No emails have come in yet.
      </p>
    )
  }
  return (
    <Table>
      <TableHeader>
        <TableRow>
          <TableHead>Received</TableHead>
          <TableHead>What happened</TableHead>
          <TableHead>Reply</TableHead>
          <TableHead>Why</TableHead>
        </TableRow>
      </TableHeader>
      <TableBody>
        {events?.map((event) => (
          <TableRow key={event.id}>
            <TableCell>{formatDate(event.created_at)}</TableCell>
            <TableCell>{outcome(event)}</TableCell>
            <TableCell className="capitalize">
              {event.result?.label ?? ""}
            </TableCell>
            <TableCell className="min-w-64 whitespace-normal">
              {event.error ?? event.result?.reason ?? event.result?.skipped}
            </TableCell>
          </TableRow>
        ))}
      </TableBody>
    </Table>
  )
}
