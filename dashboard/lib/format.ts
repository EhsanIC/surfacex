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

export function formatIps(values: string[] | null | undefined): string {
  if (!values || values.length === 0) {
    return "—"
  }
  return values.join(", ")
}
