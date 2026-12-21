import { useEffect, useState } from "react"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"
import { api, isLoggedIn, logout } from "@/lib/api"
import { errorText } from "@/lib/types"
import { ActivityPage } from "@/pages/activity"
import { ContactsPage } from "@/pages/contacts"
import { KnowledgeBasePage } from "@/pages/knowledge-base"
import { LoginPage } from "@/pages/login"

export default function App() {
  const [loggedIn, setLoggedIn] = useState(isLoggedIn())
  const [demo, setDemo] = useState<boolean | null>(null)
  const [error, setError] = useState("")

  useEffect(() => {
    if (!loggedIn) return
    api<{ demo_mode: boolean }>("/session").then(
      (session) => setDemo(session.demo_mode),
      (error) =>
        isLoggedIn() ? setError(errorText(error)) : setLoggedIn(false)
    )
  }, [loggedIn])

  if (!loggedIn) return <LoginPage onLogin={() => setLoggedIn(true)} />
  if (demo === null)
    return <p className="p-6 text-sm">{error || "Loading..."}</p>

  function logOut() {
    logout()
    setLoggedIn(false)
  }

  return (
    <div className="mx-auto max-w-6xl p-4 sm:p-6">
      <header className="mb-6 flex items-center justify-between gap-4">
        <div className="flex items-center gap-3">
          <h1 className="text-lg font-semibold">Lead follow-up</h1>
          {demo && <Badge variant="outline">Demo, no email is sent</Badge>}
        </div>
        <Button variant="ghost" onClick={logOut}>
          Log out
        </Button>
      </header>
      <Tabs defaultValue="contacts">
        <TabsList>
          <TabsTrigger value="contacts">Contacts</TabsTrigger>
          <TabsTrigger value="activity">Activity</TabsTrigger>
          <TabsTrigger value="knowledge-base">Knowledge base</TabsTrigger>
        </TabsList>
        <TabsContent value="contacts" className="mt-6">
          <ContactsPage demo={demo} />
        </TabsContent>
        <TabsContent value="activity" className="mt-6">
          <ActivityPage />
        </TabsContent>
        <TabsContent value="knowledge-base" className="mt-6">
          <KnowledgeBasePage />
        </TabsContent>
      </Tabs>
    </div>
  )
}
