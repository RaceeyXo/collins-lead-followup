import { useEffect, useState } from "react"
import { StatusBadge } from "@/components/status-badge"
import { Button } from "@/components/ui/button"
import { Label } from "@/components/ui/label"
import { Textarea } from "@/components/ui/textarea"
import { api, post } from "@/lib/api"
import {
  ACTIONS,
  errorText,
  formatDate,
  STAGES,
  type Contact,
  type InboxEvent,
  type Message,
} from "@/lib/types"

type Props = {
  id: number
  version: number
  demo: boolean
  onChange: () => void
}

export function ContactPanel({ id, version, demo, onChange }: Props) {
  const [contact, setContact] = useState<Contact | null>(null)
  const [history, setHistory] = useState<Message[]>([])
  const [reply, setReply] = useState("")
  const [busy, setBusy] = useState(false)
  const [notice, setNotice] = useState("")

  useEffect(() => {
    let current = true
    api<{ contact: Contact; history: Message[] }>(`/contacts/${id}`).then(
      (page) => {
        if (!current) return
        setContact(page.contact)
        setHistory(page.history)
      },
      (error) => current && setNotice(errorText(error))
    )
    return () => {
      current = false
    }
  }, [id, version])

  if (!contact)
    return (
      <p className="text-sm text-muted-foreground">{notice || "Loading..."}</p>
    )

  async function act(action: () => Promise<string>) {
    setBusy(true)
    try {
      setNotice(await action())
    } catch (error) {
      setNotice(errorText(error))
    } finally {
      setBusy(false)
      onChange()
    }
  }

  const change = (action: string) =>
    act(async () => {
      await post(`/contacts/${id}/followups`, { action })
      return ""
    })

  const neverEmail = () => {
    if (
      window.confirm(
        `Never email ${contact.name} again? This cannot be undone.`
      )
    ) {
      change("opt_out")
    }
  }

  const sendReply = () =>
    act(async () => {
      const result = await post<NonNullable<InboxEvent["result"]>>(
        `/demo/contacts/${id}/reply`,
        {
          body: reply,
        }
      )
      setReply("")
      return `${ACTIONS[result.action ?? ""] ?? "Done"}. ${result.reason ?? ""}`
    })

  const running = contact.status === "active" || contact.status === "sending"
  const canStart =
    contact.stage !== "active_customer" && contact.status !== "opted_out"

  return (
    <section className="flex flex-col gap-5" aria-label={contact.name}>
      <header className="flex flex-col gap-2">
        <div className="flex flex-wrap items-center gap-2">
          <h2 className="text-lg font-semibold break-words">{contact.name}</h2>
          <StatusBadge status={contact.status} />
        </div>
        <p className="text-sm text-muted-foreground">
          {STAGES[contact.stage]}, {contact.email}
        </p>
        {contact.notes && <p className="text-sm">{contact.notes}</p>}
        {contact.status_reason && (
          <p className="text-sm font-medium break-words">
            {contact.status_reason}
          </p>
        )}
        {contact.next_followup_at && (
          <p className="text-sm">
            Follow-up {contact.followup_step + 1} goes out{" "}
            {formatDate(contact.next_followup_at)}.
          </p>
        )}
        <div className="flex flex-wrap gap-2">
          {running ? (
            <Button
              size="sm"
              variant="outline"
              disabled={busy}
              onClick={() => change("pause")}
            >
              Pause follow-ups
            </Button>
          ) : (
            canStart && (
              <Button
                size="sm"
                variant="outline"
                disabled={busy}
                onClick={() => change("restart")}
              >
                Restart follow-ups
              </Button>
            )
          )}
          {contact.status !== "opted_out" && (
            <Button
              size="sm"
              variant="ghost"
              disabled={busy}
              onClick={neverEmail}
            >
              Never email again
            </Button>
          )}
        </div>
      </header>

      <ol className="flex flex-col gap-3">
        {history.map((message) => (
          <li
            key={message.id}
            className={
              message.direction === "out"
                ? "ml-8 rounded-lg bg-muted p-3"
                : "mr-8 rounded-lg border p-3"
            }
          >
            <p className="mb-2 text-xs text-muted-foreground">
              {message.direction === "out" ? "Sent" : "Received"}{" "}
              {formatDate(message.sent_at)}
              {message.label && `, sorted as ${message.label}`}
            </p>
            <p className="mb-1 text-sm font-medium break-words">
              {message.subject}
            </p>
            <p className="text-sm break-words whitespace-pre-wrap">
              {message.body}
            </p>
          </li>
        ))}
        {history.length === 0 && (
          <li className="text-sm text-muted-foreground">No messages yet.</li>
        )}
      </ol>

      {demo && (
        <div className="flex flex-col gap-2 border-t pt-4">
          <Label htmlFor="reply">Reply as {contact.name}</Label>
          <Textarea
            id="reply"
            value={reply}
            onChange={(e) => setReply(e.target.value)}
          />
          <div>
            <Button
              size="sm"
              disabled={busy || !reply.trim()}
              onClick={sendReply}
            >
              {busy ? "Working..." : "Send reply"}
            </Button>
          </div>
        </div>
      )}
      <p role="status" className="text-sm break-words">
        {notice}
      </p>
    </section>
  )
}
