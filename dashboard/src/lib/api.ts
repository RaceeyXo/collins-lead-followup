const KEY = "dashboard-login"

export function saveLogin(username: string, password: string) {
  const bytes = new TextEncoder().encode(`${username}:${password}`)
  sessionStorage.setItem(KEY, btoa(String.fromCharCode(...bytes)))
}

export function logout() {
  sessionStorage.removeItem(KEY)
}

export function isLoggedIn() {
  return sessionStorage.getItem(KEY) !== null
}

export async function api<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers)
  headers.set("Authorization", `Basic ${sessionStorage.getItem(KEY) ?? ""}`)
  // A file upload sets its own content type.
  if (typeof init.body === "string")
    headers.set("Content-Type", "application/json")

  const response = await fetch(`/api${path}`, { ...init, headers })
  if (response.status === 401) {
    logout()
    throw new Error("Wrong username or password")
  }
  if (!response.ok) {
    const detail = await response.json().then(
      (body) => body.detail,
      () => null
    )
    throw new Error(
      typeof detail === "string"
        ? detail
        : `Request failed (${response.status})`
    )
  }
  return response.json() as Promise<T>
}

export function post<T>(path: string, body?: unknown) {
  return api<T>(path, {
    method: "POST",
    body: body === undefined ? undefined : JSON.stringify(body),
  })
}
