export type Contact = {
  id: number
  name: string
  email: string
  stage: string
  notes: string
  deal_value: number
  status: string
  status_reason: string
  label: string | null
  followup_step: number
  next_followup_at: string | null
}

export type Message = {
  id: number
  direction: "in" | "out"
  kind: string
  subject: string
  body: string
  label: string | null
  sent_at: string
}

export type InboxEvent = {
  id: number
  status: string
  attempts: number
  error: string | null
  result: {
    action?: string
    label?: string
    reason?: string
    skipped?: string
  } | null
  created_at: string
}

export type Entry = {
  id: number
  section: string
  title: string
  content: string
}

export type Stats = {
  followups_sent: number
  contacted: number
  replied: number
  reply_rate: number
  deals_revived: number
  revived_value: number
}

export const STAGES: Record<string, string> = {
  qualified_lead: "Qualified lead",
  active_customer: "Active customer",
  past_customer: "Past customer",
}

export const STATUSES: Record<string, string> = {
  not_enrolled: "No follow-ups",
  active: "Following up",
  sending: "Sending",
  finished: "No reply",
  paused: "Paused",
  replied: "Replied",
  needs_owner: "Needs you",
  opted_out: "Opted out",
  bounced: "Bad address",
}

export const ACTIONS: Record<string, string> = {
  reply: "Answered",
  hand_over: "Handed to you",
  close: "Closed",
  opt_out: "Opted out",
  bounced: "Bad address",
}

export function formatDate(value: string) {
  return new Date(value).toLocaleString(undefined, {
    dateStyle: "medium",
    timeStyle: "short",
  })
}

export function errorText(error: unknown) {
  return error instanceof Error ? error.message : "Something went wrong"
}
