import Image from "next/image"
import Link from "next/link"
import { ArrowUpRightIcon, PlayIcon } from "lucide-react"

import { Badge } from "@/components/atoms/badge"
import { Button } from "@/components/atoms/button"
import { landingLinks, landingMedia } from "@/lib/landing-content"

export function LandingHero() {
  return (
    <header className="relative flex min-h-svh flex-col overflow-hidden">
      <Image
        src={landingMedia.hero}
        alt=""
        fill
        priority
        sizes="100vw"
        className="object-cover"
        aria-hidden
      />
      {/* The one gradient on the page: a dark overlay so type stays readable. */}
      <div
        aria-hidden
        className="absolute inset-0 bg-gradient-to-t from-[#030303] via-black/65 to-black/35"
      />

      <div className="relative z-10 mx-auto flex w-full max-w-[1200px] flex-1 flex-col px-5 md:px-8">
        <div className="flex items-center justify-between py-6">
          <span className="text-sm font-semibold tracking-wide text-[#fafafa] [font-family:var(--font-orbitron)]">
            SurfaceX
          </span>
          <a
            href={landingLinks.github}
            target="_blank"
            rel="noreferrer"
            className="inline-flex items-center gap-2 text-sm text-[#a3a3a3] transition-colors hover:text-[#fafafa] focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-[#FF5F1F]"
          >
            GitHub
            <ArrowUpRightIcon className="size-3.5" aria-hidden />
          </a>
        </div>

        <div className="mt-auto max-w-3xl pb-20 md:pb-28">
          <Badge
            variant="outline"
            className="rounded-none border-white/25 bg-transparent px-2.5 py-1 text-[0.6875rem] tracking-wide text-[#a3a3a3]"
          >
            Personal project
          </Badge>
          <h1 className="mt-6 text-4xl leading-[1.08] font-semibold text-[#fafafa] [font-family:var(--font-orbitron)] sm:text-5xl md:text-6xl">
            See your whole surface. Touch it as little as possible.
          </h1>
          <p className="mt-6 max-w-xl text-base leading-relaxed text-[#a3a3a3] md:text-lg">
            SurfaceX is a low-risk attack surface scanner for authorized
            security programs — subdomains, DNS, HTTP services, ports and
            change tracking, kept organized over time and scoped by design.
          </p>
          <div className="mt-9 flex flex-wrap items-center gap-3">
            <Button
              size="lg"
              nativeButton={false}
              render={
                <a
                  href={landingLinks.github}
                  target="_blank"
                  rel="noreferrer"
                />
              }
              className="h-11 rounded-none bg-[#FF5F1F] px-5 text-sm text-black hover:bg-[#FF5F1F]/90 focus-visible:border-[#FF5F1F] focus-visible:ring-[#FF5F1F]/50"
            >
              View on GitHub
              <ArrowUpRightIcon aria-hidden />
            </Button>
            <Button
              size="lg"
              variant="outline"
              nativeButton={false}
              render={<Link href={landingLinks.demoAnchor} />}
              className="h-11 rounded-none border-white/25 bg-transparent px-5 text-sm text-[#fafafa] hover:bg-white/5 hover:text-[#fafafa] focus-visible:border-[#FF5F1F] focus-visible:ring-[#FF5F1F]/50"
            >
              <PlayIcon aria-hidden />
              Watch demo
            </Button>
          </div>
        </div>
      </div>
    </header>
  )
}
