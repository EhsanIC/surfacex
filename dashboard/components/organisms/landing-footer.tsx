import Link from "next/link"
import { ArrowUpRightIcon, MailIcon } from "lucide-react"

import { landingLinks } from "@/lib/landing-content"

const linkClassName =
  "inline-flex items-center gap-2 text-sm text-[#a3a3a3] transition-colors hover:text-[#fafafa] focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-[#FF5F1F]"
const placeholderClassName =
  "inline-flex items-center gap-2 text-sm text-[#a3a3a3]/70"

export function LandingFooter() {
  return (
    <footer className="border-t border-white/10">
      <div className="mx-auto w-full max-w-[1200px] px-5 py-12 md:px-8">
        <div className="flex flex-col gap-6 sm:flex-row sm:items-center sm:justify-between">
          <span className="text-sm font-semibold tracking-wide text-[#fafafa] [font-family:var(--font-orbitron)]">
            SurfaceX
          </span>
          <nav aria-label="Footer" className="flex flex-wrap items-center gap-x-6 gap-y-3">
            <a
              href={landingLinks.github}
              target="_blank"
              rel="noreferrer"
              className={linkClassName}
            >
              GitHub
              <ArrowUpRightIcon className="size-3.5" aria-hidden />
            </a>
            {landingLinks.linkedin ? (
              <a
                href={landingLinks.linkedin}
                target="_blank"
                rel="noreferrer"
                className={linkClassName}
              >
                LinkedIn
                <ArrowUpRightIcon className="size-3.5" aria-hidden />
              </a>
            ) : (
              <span className={placeholderClassName} title="Add your LinkedIn URL in lib/landing-content.ts">
                LinkedIn
                <span className="text-[0.625rem]">(link to add)</span>
              </span>
            )}
            {landingLinks.email ? (
              <a href={`mailto:${landingLinks.email}`} className={linkClassName}>
                <MailIcon className="size-4" aria-hidden />
                Email
              </a>
            ) : (
              <span className={placeholderClassName} title="Add your email in lib/landing-content.ts">
                <MailIcon className="size-4" aria-hidden />
                Email
                <span className="text-[0.625rem]">(link to add)</span>
              </span>
            )}
            <Link href={landingLinks.demoAnchor} className={linkClassName}>
              Demo
            </Link>
          </nav>
        </div>
        <p className="mt-10 text-xs text-[#a3a3a3]">
          For security testing you are authorized to perform.
        </p>
      </div>
    </footer>
  )
}
