import { mockFetch, mockFetchBlob } from "@/lib/mock/backend"

export { ApiError, errorMessage } from "@/lib/api-error"

/**
 * Mockup data client.
 *
 * Everything is served from the bundled static snapshot in
 * lib/mock/dataset.json; no request leaves the browser. The function shapes
 * stay the same as the old API client so hooks and components keep working.
 */
export async function apiFetch<T>(
  path: string,
  init: RequestInit = {}
): Promise<T> {
  return mockFetch<T>(path, init)
}

/** Build a CSV export blob from the same static snapshot. */
export async function apiFetchBlob(path: string): Promise<Blob> {
  return mockFetchBlob(path)
}
