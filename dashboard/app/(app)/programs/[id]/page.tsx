import Link from "next/link"

import { buttonVariants } from "@/components/atoms/button"
import { EmptyState } from "@/components/molecules/empty-state"
import { ProgramDetail } from "./program-detail"

export const instant = false

export default async function ProgramPage({
  params,
}: {
  params: Promise<{ id: string }>
}) {
  const { id } = await params
  const programId = Number(id)

  if (!Number.isInteger(programId) || programId <= 0) {
    return (
      <EmptyState
        title="Invalid program"
        description="The program id in the URL is not a number."
        action={
          <Link href="/programs" className={buttonVariants({ size: "sm" })}>
            Back to programs
          </Link>
        }
      />
    )
  }

  return <ProgramDetail programId={programId} />
}
