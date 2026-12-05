import { Badge } from "@/components/atoms/badge"

type TagListProps = {
  values: string[]
  limit?: number
  empty?: string
}

export function TagList({ values, limit, empty = "—" }: TagListProps) {
  if (values.length === 0) {
    return <span className="text-muted-foreground">{empty}</span>
  }

  const visible = limit ? values.slice(0, limit) : values
  const hidden = values.length - visible.length

  return (
    <div className="flex flex-wrap gap-1">
      {visible.map((value) => (
        <Badge key={value} variant="outline">
          {value}
        </Badge>
      ))}
      {hidden > 0 ? <Badge variant="muted">+{hidden}</Badge> : null}
    </div>
  )
}
