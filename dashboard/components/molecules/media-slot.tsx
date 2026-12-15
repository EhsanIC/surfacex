import Image from "next/image"
import { PlayIcon } from "lucide-react"

import { cn } from "cn"

type MediaSlotProps = {
  /** Caption shown under the frame, e.g. "Dashboard — programs and results". */
  caption: string
  /** Fill this in dashboard/lib/landing-content.ts to show a real asset. */
  src?: string | null
  poster?: string
  kind?: "image" | "video"
  /** Tailwind aspect-ratio class, e.g. "aspect-[16/9]". */
  aspectClassName?: string
  className?: string
}

// Sharp-cornered 1px-bordered frame for screenshots / the demo video.
// Renders the real asset when `src` is set in landing-content.ts,
// otherwise a quiet placeholder slot naming the expected file path.
export function MediaSlot({
  caption,
  src,
  poster,
  kind = "image",
  aspectClassName = "aspect-[16/9]",
  className,
}: MediaSlotProps) {
  const expectedPath =
    kind === "video" ? "public/landing/demo.mp4" : "public/landing/…png"

  return (
    <figure className={className}>
      <div
        className={cn(
          "relative w-full overflow-hidden border border-white/15 bg-white/[0.02]",
          aspectClassName
        )}
      >
        {src && kind === "image" ? (
          <Image
            src={src}
            alt={caption}
            fill
            sizes="(min-width: 768px) 1200px, 100vw"
            className="object-cover"
          />
        ) : src && kind === "video" ? (
          <video
            src={src}
            poster={poster}
            controls
            playsInline
            preload="metadata"
            className="absolute inset-0 h-full w-full object-contain"
          >
            <track kind="captions" />
          </video>
        ) : (
          <div className="absolute inset-0 flex flex-col items-center justify-center gap-3 p-6 text-center">
            {kind === "video" ? (
              <span className="flex size-12 items-center justify-center border border-[#FF5F1F] text-[#FF5F1F]">
                <PlayIcon className="size-5" aria-hidden />
              </span>
            ) : null}
            <p className="text-sm text-[#a3a3a3]">{caption}</p>
            <p className="font-mono text-xs text-[#a3a3a3]/70">
              Drop the file at {expectedPath} — see lib/landing-content.ts
            </p>
          </div>
        )}
      </div>
      <figcaption className="mt-3 text-xs leading-relaxed text-[#a3a3a3]">
        {caption}
      </figcaption>
    </figure>
  )
}
