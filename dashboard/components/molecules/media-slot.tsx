import Image from "next/image"

import { cn } from "cn"

type MediaSlotProps = {
  /** Placeholder label from the design file, e.g. "Change tracking". */
  label: string
  /** Set in lib/landing-content.ts to render the real screenshot. */
  src?: string | null
  /** Tailwind aspect-ratio class, e.g. "aspect-[16/8]". */
  aspectClassName?: string
  className?: string
}

// 1px-bordered media frame (design .box > .slot). With no src it shows
// the design's centred placeholder label; drop the file at the path in
// lib/landing-content.ts and it swaps for a next/image screenshot.
export function MediaSlot({
  label,
  src,
  aspectClassName = "aspect-[16/9]",
  className,
}: MediaSlotProps) {
  return (
    <div
      className={cn(
        "border border-[#232323] bg-[rgba(10,10,10,0.8)] p-2.5",
        className
      )}
    >
      <div
        className={cn(
          "relative flex w-full items-center justify-center overflow-hidden bg-[#0c0c0c] text-sm text-[#8a8a8a]",
          aspectClassName
        )}
      >
        {src ? (
          <Image
            src={src}
            alt={label}
            fill
            sizes="(min-width: 768px) 1072px, 100vw"
            className="object-cover"
          />
        ) : (
          <span>{label}</span>
        )}
      </div>
    </div>
  )
}
