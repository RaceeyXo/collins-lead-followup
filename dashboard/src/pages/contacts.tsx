import { useCallback, useEffect, useState } from "react"
import { AddContact } from "@/components/add-contact"
import { ContactPanel } from "@/components/contact-panel"
import { StatusBadge } from "@/components/status-badge"
import { Button } from "@/components/ui/button"
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table"
import { api, post } from "@/lib/api"
import { errorText, STAGES, type Contact, type Stats } from "@/lib/types"

export function ContactsPage({ demo }: { demo: boolean }) {
  const [contacts, setContacts] = useState<Contact[] | null>(null)
  const [stats, setStats] = useState<Stats | null>(null)
  const [stage, setStage] = useState<string | null>(null)
  const [selectedId, setSelectedId] = useState<number | null>(null)
  const [version, setVersion] = useState(0)
  const [busy, setBusy] = useState("")
  const [notice, setNotice] = useState("")

  const refresh = useCallback(() => setVersion((v) => v + 1), [])

  useEffect(() => {
    Promise.all([api<Contact[]>("/contacts"), api<Stats>("/stats")]).then(
      ([contacts, stats]) => {
        setContacts(contacts)
        setStats(stats)
      },
      (error) => setNotice(errorText(error))
    )
  }, [version])

  async function run(name: string, action: () => Promise<string>) {
    setBusy(name)
    setNotice("")
    try {
      setNotice(await action())
    } catch (error) {
      setNotice(errorText(error))
    } finally {
      setBusy("")
      refresh()
    }
  }

  const checkNow = () =>
    run("check", async () => {
      const r = await post<{ messages: number; sent: number; failed: number }>(
        "/run"
      )
      return `${r.messages} messages read, ${r.sent} follow-ups sent, ${r.failed} failed.`
    })

  const fastForward = (days: number) =>
    run(`forward-${days}`, async () => {
      const r = await post<{ days: number; sent: number; failed: number }>(
        "/demo/fast-forward",
        {
          days,
        }
      )
      return r.failed
        ? `Stopped on day ${r.days}: an email could not be written. Open the contact to see why.`
        : `${r.days} ${r.days === 1 ? "day" : "days"} later: ${r.sent} follow-ups sent.`
    })

  const upload = (file: File) =>
    run("import", async () => {
      const body = new FormData()
      body.append("file", file)
      const r = await api<{ imported: number; updated: number }>(
        "/contacts/import",
        {
          method: "POST",
          body,
        }
      )
      return `${r.imported} contacts added, ${r.updated} updated.`
    })

  const shown =
    contacts?.filter((c) => stage === null || c.stage === stage) ?? []

  return (
    <div className="flex flex-col gap-6">
      {stats && (
        <dl className="grid grid-cols-2 gap-x-6 gap-y-4 border-b pb-6 sm:grid-cols-4">
          <Stat
            label="Follow-ups sent"
            value={stats.followups_sent.toLocaleString()}
          />
          <Stat
            label="Reply rate"
            value={`${Math.round(stats.reply_rate * 100)}%`}
            note={`${stats.replied} of ${stats.contacted} contacts`}
          />
          <Stat
            label="Deals revived"
            value={stats.deals_revived.toLocaleString()}
          />
          <Stat
            label="Value of revived deals"
            value={stats.revived_value.toLocaleString()}
          />
        </dl>
      )}

      <div className="flex flex-wrap items-center gap-2">
        {demo ? (
          <>
            <Button onClick={() => fastForward(1)} disabled={busy !== ""}>
              {busy === "forward-1" ? "Working..." : "Next day"}
            </Button>
            <Button
              variant="outline"
              onClick={() => fastForward(7)}
              disabled={busy !== ""}
            >
              {busy === "forward-7" ? "Working..." : "Next week"}
            </Button>
          </>
        ) : (
          <Button onClick={checkNow} disabled={busy !== ""}>
            {busy === "check" ? "Checking..." : "Check inbox now"}
          </Button>
        )}
        <Button asChild variant="outline">
          <label className="cursor-pointer focus-within:ring-2">
            {busy === "import" ? "Importing..." : "Import CSV"}
            <input
              type="file"
              accept=".csv,text/csv"
              className="sr-only"
              disabled={busy !== ""}
              onChange={(e) => {
                const file = e.target.files?.[0]
                e.target.value = ""
                if (file) upload(file)
              }}
            />
          </label>
        </Button>
        <AddContact onAdded={refresh} />
        <p role="status" className="text-sm text-muted-foreground">
          {notice}
        </p>
      </div>

      <div
        className="flex flex-wrap gap-1"
        role="group"
        aria-label="Filter by stage"
      >
        {[null, ...Object.keys(STAGES)].map((key) => (
          <Button
            key={key ?? "all"}
            size="sm"
            variant={stage === key ? "secondary" : "ghost"}
            aria-pressed={stage === key}
            onClick={() => setStage(key)}
          >
            {key === null ? "All" : STAGES[key]}
          </Button>
        ))}
      </div>

      <div className="grid items-start gap-8 lg:grid-cols-2">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Contact</TableHead>
              <TableHead>Status</TableHead>
              <TableHead>Reply</TableHead>
              <TableHead className="text-right">Deal</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {shown.map((contact) => (
              <TableRow
                key={contact.id}
                data-state={contact.id === selectedId ? "selected" : undefined}
                className="cursor-pointer"
                onClick={() => setSelectedId(contact.id)}
              >
                <TableCell className="max-w-56">
                  <button className="block max-w-full truncate text-left font-medium">
                    {contact.name}
                  </button>
                  <span className="block truncate text-muted-foreground">
                    {contact.email}
                  </span>
                </TableCell>
                <TableCell>
                  <StatusBadge status={contact.status} />
                </TableCell>
                <TableCell className="capitalize">
                  {contact.label ?? ""}
                </TableCell>
                <TableCell className="text-right tabular-nums">
                  {contact.deal_value
                    ? contact.deal_value.toLocaleString()
                    : ""}
                </TableCell>
              </TableRow>
            ))}
            {contacts && shown.length === 0 && (
              <TableRow>
                <TableCell colSpan={4} className="text-muted-foreground">
                  No contacts here yet. Import a CSV or add one.
                </TableCell>
              </TableRow>
            )}
          </TableBody>
        </Table>

        {selectedId === null ? (
          <p className="text-sm text-muted-foreground">
            Select a contact to see the conversation and the next follow-up.
          </p>
        ) : (
          <ContactPanel
            key={selectedId}
            id={selectedId}
            version={version}
            demo={demo}
            onChange={refresh}
          />
        )}
      </div>
    </div>
  )
}

function Stat({
  label,
  value,
  note,
}: {
  label: string
  value: string
  note?: string
}) {
  return (
    <div>
      <dt className="text-sm text-muted-foreground">{label}</dt>
      <dd className="text-2xl font-semibold tabular-nums">{value}</dd>
      {note && <dd className="text-sm text-muted-foreground">{note}</dd>}
    </div>
  )
}
