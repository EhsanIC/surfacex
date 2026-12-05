const API_BASE = "/api/backend"

type ErrorDetail =
  | string
  | Array<{ msg?: string; loc?: Array<string | number> }>
  | undefined

export class ApiError extends Error {
  status: number

  constructor(status: number, message: string) {
    super(message)
    this.name = "ApiError"
    this.status = status
  }
}

function detailMessage(detail: ErrorDetail, fallback: string): string {
  if (!detail) {
    return fallback
  }

  if (typeof detail === "string") {
    return detail
  }

  if (Array.isArray(detail)) {
    const messages = detail
      .map((item) => item.msg)
      .filter((message): message is string => Boolean(message))
    if (messages.length > 0) {
      return messages.join("; ")
    }
  }

  return fallback
}

export async function apiFetch<T>(
  path: string,
  init: RequestInit = {}
): Promise<T> {
  const headers = new Headers(init.headers)
  if (init.body && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json")
  }

  let response: Response
  try {
    response = await fetch(`${API_BASE}${path}`, {
      ...init,
      credentials: "include",
      cache: "no-store",
      headers,
    })
  } catch {
    throw new ApiError(
      0,
      "Cannot reach the API. Check that the FastAPI server is running."
    )
  }

  const text = await response.text()
  let data: unknown = null
  if (text) {
    try {
      data = JSON.parse(text)
    } catch {
      data = null
    }
  }

  if (!response.ok) {
    if (
      response.status === 401 &&
      path !== "/auth/login" &&
      typeof window !== "undefined"
    ) {
      window.dispatchEvent(new Event("surfacex:unauthorized"))
    }

    const detail =
      data && typeof data === "object" && "detail" in data
        ? (data as { detail?: ErrorDetail }).detail
        : undefined
    throw new ApiError(
      response.status,
      detailMessage(detail, `Request failed (${response.status})`)
    )
  }

  return data as T
}

export function errorMessage(error: unknown): string {
  if (error instanceof ApiError) {
    return error.message
  }
  if (error instanceof Error) {
    return error.message
  }
  return "Something went wrong"
}
