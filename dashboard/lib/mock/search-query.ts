/**
 * Static port of api/services/search_query.py.
 *
 * Keeps the same query grammar the dashboard's search box and chips already
 * use, so the mockup behaves like the real API: all terms are ANDed, values
 * may be double-quoted, and syntax errors carry the same friendly wording.
 */

const KEYS = new Set(["tech", "port", "status", "title", "domain", "new", "cdn"])
const KEY_SET = new Set([...KEYS, "finding"])
const USAGE =
  "Expected terms like: tech:wordpress port:443 status:200 title:login domain:example.com new:7d cdn:false — or plain words to search hosts and titles."

const LABEL = "[a-z0-9_](?:[a-z0-9_-]*[a-z0-9_])?"
const HOST_RE = new RegExp(`^${LABEL}(?:\\.${LABEL})*$`)

export type SearchQuery = {
  freeText: string[]
  tech: string[]
  ports: number[]
  statuses: number[]
  titles: string[]
  domains: string[]
  // new=false: no new-filter. new=true + newDays=null: unacknowledged at
  // any age. new=true + days=N: unacknowledged within the last N days.
  new: boolean
  newDays: number | null
  cdn: boolean | null
}

export class SearchSyntaxError extends Error {
  constructor(message: string) {
    super(message)
    this.name = "SearchSyntaxError"
  }
}

function friendly(key: string, problem: string): SearchSyntaxError {
  if (key === "finding") {
    return new SearchSyntaxError(
      `Findings aren't collected yet — there is no vulnerability stage to search. ${USAGE}`
    )
  }
  return new SearchSyntaxError(`${problem}. ${USAGE}`)
}

function tokenize(text: string): string[] {
  const tokens: string[] = []
  let current = ""
  let inQuotes = false
  let started = false

  for (const char of text) {
    if (char === '"') {
      inQuotes = !inQuotes
      started = true
      continue
    }
    if (/\s/.test(char) && !inQuotes) {
      if (started) {
        tokens.push(current)
        current = ""
        started = false
      }
      continue
    }
    current += char
    started = true
  }
  if (inQuotes) {
    throw new SearchSyntaxError(`Unterminated quote in search. ${USAGE}`)
  }
  if (started) {
    tokens.push(current)
  }
  return tokens
}

function normalizeHostname(value: string): string | null {
  let host = value.trim().toLowerCase().replace(/\.+$/, "")
  if (host.startsWith("*.")) {
    host = host.slice(2)
  }
  host = host.replace(/\.+$/, "")
  return HOST_RE.test(host) ? host : null
}

function intValue(
  key: string,
  value: string,
  { lo, hi }: { lo: number; hi: number }
): number {
  if (!/^-?\d+$/.test(value)) {
    throw friendly(key, `Invalid ${key} value '${value}'`)
  }
  const number = Number(value)
  if (number < lo || number > hi) {
    throw friendly(key, `${key} value '${value}' is out of range (${lo}–${hi})`)
  }
  return number
}

export function parseSearchQuery(text: string | null | undefined): SearchQuery {
  const query: SearchQuery = {
    freeText: [],
    tech: [],
    ports: [],
    statuses: [],
    titles: [],
    domains: [],
    new: false,
    newDays: null,
    cdn: null,
  }
  if (!text || !text.trim()) {
    return query
  }

  for (const token of tokenize(text)) {
    const separator = token.indexOf(":")
    const prefix = separator === -1 ? token : token.slice(0, separator)
    const value = separator === -1 ? "" : token.slice(separator + 1)
    const key = prefix.trim().toLowerCase()

    if (separator === -1 || !KEY_SET.has(key)) {
      if (
        separator !== -1 &&
        !token.includes("://") &&
        /^[a-z_]+$/.test(key)
      ) {
        throw friendly(key, `Unknown search key '${prefix}:'`)
      }
      query.freeText.push(token)
      continue
    }

    if (key === "finding") {
      throw friendly(key, "")
    }
    if (key === "new" && !value.trim()) {
      query.new = true
      query.newDays = null
      continue
    }
    if (!value.trim()) {
      throw friendly(key, `Missing value for ${key}:`)
    }
    const cleaned = value.trim()

    if (key === "tech") {
      query.tech.push(cleaned)
    } else if (key === "title") {
      query.titles.push(cleaned)
    } else if (key === "port") {
      query.ports.push(intValue(key, cleaned, { lo: 1, hi: 65535 }))
    } else if (key === "status") {
      query.statuses.push(intValue(key, cleaned, { lo: 100, hi: 599 }))
    } else if (key === "domain") {
      const domain = normalizeHostname(cleaned)
      if (domain === null) {
        throw friendly(key, `Invalid domain '${cleaned}'`)
      }
      query.domains.push(domain)
    } else if (key === "new") {
      const match = /^(\d+)d$/.exec(cleaned.toLowerCase())
      if (match === null) {
        throw friendly(key, `Invalid new: value '${cleaned}' (try new:7d)`)
      }
      query.new = true
      query.newDays = Number(match[1])
    } else if (key === "cdn") {
      const lowered = cleaned.toLowerCase()
      if (["true", "yes", "1"].includes(lowered)) {
        query.cdn = true
      } else if (["false", "no", "0"].includes(lowered)) {
        query.cdn = false
      } else {
        throw friendly(
          key,
          `Invalid cdn value '${cleaned}' (try cdn:true or cdn:false)`
        )
      }
    }
  }

  return query
}
