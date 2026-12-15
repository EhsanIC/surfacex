import { cn } from "cn"

type LandingSectionProps = {
  id: string
  title: string
  description?: string
  children: React.ReactNode
  className?: string
}

// One numbered-by-order section block for the landing page. Sentence-case
// heading, no eyebrow label, generous spacing, left-aligned.
export function LandingSection({
  id,
  title,
  description,
  children,
  className,
}: LandingSectionProps) {
  return (
    <section
      id={id}
      aria-labelledby={`${id}-title`}
      className={cn(
        "scroll-mt-16 border-t border-white/10 py-16 md:py-24",
        className
      )}
    >
      <div className="mx-auto w-full max-w-[1200px] px-5 md:px-8">
        <div className="max-w-2xl">
          <h2
            id={`${id}-title`}
            className="text-2xl font-medium tracking-tight text-[#fafafa] md:text-3xl"
          >
            {title}
          </h2>
          {description ? (
            <p className="mt-3 text-base leading-relaxed text-[#a3a3a3]">
              {description}
            </p>
          ) : null}
        </div>
        <div className="mt-10">{children}</div>
      </div>
    </section>
  )
}
