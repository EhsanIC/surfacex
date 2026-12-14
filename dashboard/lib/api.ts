const API_BASE = "/api/backend"
const UNREACHABLE_MESSAGE =
  "Cannot reach the API. Check that the FastAPI server is running."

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
    throw new ApiError(0, UNREACHABLE_MESSAGE)
  }

  // A dead rewrite target makes Next.js answer with a plain-text 5xx page.
  // FastAPI always answers with JSON, so a non-JSON 5xx is a proxy failure.
  const contentType = response.headers.get("content-type") ?? ""
  const isJson = contentType.toLowerCase().includes("application/json")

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
    if (!isJson && response.status >= 500) {
      throw new ApiError(0, UNREACHABLE_MESSAGE)
    }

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

/** Fetch a binary response (CSV export) with the same error handling. */
export async function apiFetchBlob(path: string): Promise<Blob> {
  let response: Response
  try {
    response = await fetch(`${API_BASE}${path}`, {
      credentials: "include",
      cache: "no-store",
    })
  } catch {
    throw new ApiError(0, UNREACHABLE_MESSAGE)
  }

  if (!response.ok) {
    const text = await response.text()
    let data: unknown = null
    if (text) {
      try {
        data = JSON.parse(text)
      } catch {
        data = null
      }
    }
    if (response.status === 401 && typeof window !== "undefined") {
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

  return response.blob()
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
