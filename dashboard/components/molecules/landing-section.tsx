import { cn } from "cn"

// Shared landing layout primitives, matching the design file:
// .wrap = max-width 1200px with 64px side padding (24px under 768px),
// .sec = 80px top padding, h2 38px/500, .lead 17px muted max-width 560px.

export function LandingContainer({
  children,
  className,
}: {
  children: React.ReactNode
  className?: string
}) {
  return (
    <div
      className={cn(
        "mx-auto w-full max-w-[1200px] px-6 md:px-16",
        className
      )}
    >
      {children}
    </div>
  )
}

export function LandingSection({
  id,
  title,
  lead,
  children,
  className,
}: {
  id?: string
  title: string
  lead?: string
  children: React.ReactNode
  className?: string
}) {
  return (
    <section id={id} className={cn("scroll-mt-10 pt-20", className)}>
      <LandingContainer>
        <h2 className="m-0 text-[32px] leading-[1.15] font-medium text-[#fafafa] md:text-[38px]">
          {title}
        </h2>
        {lead ? (
          <p className="mt-3.5 mb-0 max-w-[560px] text-[17px] leading-[1.6] text-[#a3a3a3]">
            {lead}
          </p>
        ) : null}
        {children}
      </LandingContainer>
    </section>
  )
}

export const landingCardClass =
  "border border-[#232323] bg-[rgba(10,10,10,0.8)] p-6"

export function LandingCard({
  title,
  text,
  titleClassName,
  className,
}: {
  title: string
  text: string
  titleClassName?: string
  className?: string
}) {
  return (
    <div className={cn(landingCardClass, className)}>
      <h3
        className={cn(
          "m-0 mb-2 text-lg font-medium text-[#fafafa]",
          titleClassName
        )}
      >
        {title}
      </h3>
      <p className="m-0 text-[15px] leading-[1.55] text-[#a3a3a3]">{text}</p>
    </div>
  )
}
