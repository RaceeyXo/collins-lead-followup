import { useState } from "react"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Textarea } from "@/components/ui/textarea"
import { post } from "@/lib/api"
import { errorText, STAGES } from "@/lib/types"

export function AddContact({ onAdded }: { onAdded: () => void }) {
  const [open, setOpen] = useState(false)
  const [error, setError] = useState("")

  async function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    try {
      await post("/contacts", {
        name: form.get("name"),
        email: form.get("email"),
        stage: form.get("stage"),
        deal_value: Number(form.get("deal_value")) || 0,
        notes: form.get("notes"),
      })
      setOpen(false)
      setError("")
      onAdded()
    } catch (error) {
      setError(errorText(error))
    }
  }

  if (!open) {
    return (
      <Button variant="outline" onClick={() => setOpen(true)}>
        Add contact
      </Button>
    )
  }
  return (
    <form
      onSubmit={submit}
      className="order-last grid w-full gap-4 rounded-lg border p-4 sm:grid-cols-2"
    >
      <Field name="name" label="Name">
        <Input id="name" name="name" required autoFocus />
      </Field>
      <Field name="email" label="Email">
        <Input id="email" name="email" type="email" required />
      </Field>
      <Field name="stage" label="Stage">
        <select
          id="stage"
          name="stage"
          className="h-9 rounded-md border bg-background px-3 text-sm"
        >
          {Object.entries(STAGES).map(([value, label]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </select>
      </Field>
      <Field name="deal_value" label="Deal value">
        <Input
          id="deal_value"
          name="deal_value"
          type="number"
          min="0"
          step="any"
        />
      </Field>
      <div className="sm:col-span-2">
        <Field name="notes" label="Notes for the AI writer">
          <Textarea
            id="notes"
            name="notes"
            placeholder="What did you last talk about?"
          />
        </Field>
      </div>
      <div className="flex items-center gap-2 sm:col-span-2">
        <Button type="submit">Save contact</Button>
        <Button type="button" variant="ghost" onClick={() => setOpen(false)}>
          Cancel
        </Button>
        {error && (
          <p role="alert" className="text-sm text-destructive">
            {error}
          </p>
        )}
      </div>
    </form>
  )
}

function Field(props: {
  name: string
  label: string
  children: React.ReactNode
}) {
  return (
    <div className="flex flex-col gap-2">
      <Label htmlFor={props.name}>{props.label}</Label>
      {props.children}
    </div>
  )
}
