import { useEffect, useState } from "react"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Textarea } from "@/components/ui/textarea"
import { api } from "@/lib/api"
import { errorText, type Entry } from "@/lib/types"

export function KnowledgeBasePage() {
  const [entries, setEntries] = useState<Entry[]>([])
  const [draft, setDraft] = useState<Entry | null>(null)
  const [notice, setNotice] = useState("")

  useEffect(() => {
    api<Entry[]>("/knowledge-base").then(setEntries, (error) =>
      setNotice(errorText(error))
    )
  }, [])

  function edit(entry: Entry) {
    setDraft(entry)
    setNotice("")
  }

  async function save(entry: Entry) {
    try {
      const updated = await api<Entry>(`/knowledge-base/${entry.id}`, {
        method: "PUT",
        body: JSON.stringify({ title: entry.title, content: entry.content }),
      })
      setEntries((all) => all.map((e) => (e.id === updated.id ? updated : e)))
      setNotice("Saved. The next answer uses it.")
    } catch (error) {
      setNotice(errorText(error))
    }
  }

  const sections = [...new Set(entries.map((entry) => entry.section))]

  return (
    <div className="grid gap-8 lg:grid-cols-[240px_1fr]">
      <nav className="flex flex-col gap-4" aria-label="Knowledge base entries">
        {sections.map((section) => (
          <div key={section}>
            <p className="mb-1 px-2 text-sm text-muted-foreground">{section}</p>
            {entries
              .filter((entry) => entry.section === section)
              .map((entry) => (
                <button
                  key={entry.id}
                  onClick={() => edit(entry)}
                  aria-current={entry.id === draft?.id}
                  className="block w-full rounded px-2 py-1 text-left text-sm hover:bg-muted aria-[current=true]:bg-muted aria-[current=true]:font-medium"
                >
                  {entry.title}
                </button>
              ))}
          </div>
        ))}
      </nav>

      <div className="flex flex-col gap-4">
        {draft ? (
          <>
            <div className="flex flex-col gap-2">
              <Label htmlFor="title">Title</Label>
              <Input
                id="title"
                value={draft.title}
                onChange={(e) => setDraft({ ...draft, title: e.target.value })}
              />
            </div>
            <div className="flex flex-col gap-2">
              <Label htmlFor="content">Content</Label>
              <Textarea
                id="content"
                value={draft.content}
                onChange={(e) =>
                  setDraft({ ...draft, content: e.target.value })
                }
                className="min-h-72"
              />
            </div>
            <div>
              <Button
                onClick={() => save(draft)}
                disabled={!draft.title.trim() || !draft.content.trim()}
              >
                Save
              </Button>
            </div>
          </>
        ) : (
          <p className="text-sm text-muted-foreground">
            The AI answers replies only with what is written here. Select an
            entry to edit it.
          </p>
        )}
        <p role="status" className="text-sm">
          {notice}
        </p>
      </div>
    </div>
  )
}
