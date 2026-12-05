import { TagList } from "@/components/molecules/tag-list"

export function SourceBadges({ sources }: { sources: string[] }) {
  return <TagList values={sources} />
}
