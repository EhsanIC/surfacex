export function formatDate(value: string | null | undefined): string {
  if (!value) {
    return "—"
  }

  const date = new Date(value)
  if (Number.isNaN(date.getTime())) {
    return "—"
  }

  return new Intl.DateTimeFormat(undefined, {
    dateStyle: "medium",
    timeStyle: "short",
  }).format(date)
}

export function formatNumber(value: number | null | undefined): string {
  return value === null || value === undefined ? "—" : String(value)
}

const RELATIVE_UNITS: Array<[Intl.RelativeTimeFormatUnit, number]> = [
  ["year", 60 * 60 * 24 * 365],
  ["month", 60 * 60 * 24 * 30],
  ["week", 60 * 60 * 24 * 7],
  ["day", 60 * 60 * 24],
  ["hour", 60 * 60],
  ["minute", 60],
  ["second", 1],
]

export function formatRelativeTime(
  value: string | null | undefined
): string {
  if (!value) {
    return "never"
  }

  const date = new Date(value)
  if (Number.isNaN(date.getTime())) {
    return "never"
  }

  const seconds = Math.round((date.getTime() - Date.now()) / 1000)
  if (Math.abs(seconds) < 45) {
    return "just now"
  }

  const formatter = new Intl.RelativeTimeFormat(undefined, {
    numeric: "auto",
  })

  for (const [unit, unitSeconds] of RELATIVE_UNITS) {
    if (Math.abs(seconds) >= unitSeconds || unit === "second") {
      return formatter.format(Math.round(seconds / unitSeconds), unit)
    }
  }

  return "just now"
}

export function formatIps(values: string[] | null | undefined): string {
  if (!values || values.length === 0) {
    return "—"
  }
  return values.join(", ")
}
