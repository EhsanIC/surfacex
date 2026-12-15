import { apiFetch } from "@/lib/api"

/**
 * A tiny in-memory cache for dashboard reads.
 *
 * Two things cause duplicate requests otherwise:
 * - React strict mode mounts effects twice in development.
 * - Navigating between pages remounts every hook.
 *
 * `force` still shares an in-flight request for the same path, so a refresh
 * click and a mount cannot race, but it ignores a already-settled entry.
 * Mutations should call `force` (or `clearQueryCache`) so the next read is
 * fresh.
 */

const DEFAULT_TTL_MS = 5000

type CacheEntry = {
  data?: unknown
  promise?: Promise<unknown>
  expires: number
}

const cache = new Map<string, CacheEntry>()

export function clearQueryCache(pathPrefix?: string): void {
  if (!pathPrefix) {
    cache.clear()
    return
  }

  for (const key of cache.keys()) {
    if (key.startsWith(pathPrefix)) {
      cache.delete(key)
    }
  }
}

/** Last response for a path, even if its TTL has expired or a refresh is in flight. */
export function peekCached<T>(path: string): T | undefined {
  const entry = cache.get(path)
  return entry && entry.data !== undefined ? (entry.data as T) : undefined
}

export function cachedApiFetch<T>(
  path: string,
  { force = false, ttl = DEFAULT_TTL_MS }: { force?: boolean; ttl?: number } = {}
): Promise<T> {
  const now = Date.now()
  const existing = cache.get(path)

  if (existing) {
    if (existing.promise && !force) {
      return existing.promise as Promise<T>
    }
    if (!force && existing.expires > now) {
      return Promise.resolve(existing.data as T)
    }
  }

  const entry: CacheEntry = {
    data: !force ? existing?.data : undefined,
    expires: now + ttl,
  }
  const request = apiFetch<T>(path)
    .then((data) => {
      // A newer request may have replaced this entry while it was in flight.
      if (cache.get(path) === entry) {
        cache.set(path, { data, expires: Date.now() + ttl })
      }
      return data
    })
    .catch((error) => {
      if (cache.get(path) === entry) {
        cache.delete(path)
      }
      throw error
    })

  entry.promise = request
  cache.set(path, entry)
  return request
}
