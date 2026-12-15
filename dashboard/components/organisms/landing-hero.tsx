import Image from "next/image"

import { LandingContainer } from "@/components/molecules/landing-section"
import { landingLinks } from "@/lib/landing-content"

const focusClass =
  "focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-[#FF5F1F]"

// Design .btn: 15px 28px padding, 13px uppercase tracked, 44px min tap
// target. Primary is orange on black; .g is the ghost variant.
const primaryBtnClass =
  "inline-flex min-h-11 items-center justify-center bg-[#FF5F1F] px-7 text-[13px] font-semibold tracking-[0.14em] text-black uppercase transition-colors hover:bg-[#fafafa] " +
  focusClass
const ghostBtnClass =
  "inline-flex min-h-11 items-center justify-center border border-[rgba(255,255,255,0.3)] bg-[rgba(0,0,0,0.45)] px-7 text-[13px] font-semibold tracking-[0.14em] text-[#fafafa] uppercase transition-colors hover:bg-[#fafafa] hover:text-black " +
  focusClass

export function LandingHero() {
  return (
    <header className="relative">
      {/* Hero image layer: 900px tall, 60% 40% cover, dissolving into the
          page via the two gradients. Sits below the particle field. */}
      <div aria-hidden className="absolute inset-x-0 top-0 z-0 h-[900px]">
        <Image
          src="/landing/hero.jpg"
          alt=""
          fill
          priority
          sizes="100vw"
          className="object-cover object-[60%_40%]"
        />
        <div className="absolute inset-0 bg-[linear-gradient(90deg,rgba(3,3,3,0.85)_0%,rgba(3,3,3,0.35)_55%,rgba(3,3,3,0)_100%)]" />
        <div className="absolute inset-0 bg-[linear-gradient(180deg,rgba(3,3,3,0)_55%,#030303_100%)]" />
      </div>

      <div className="relative z-10">
        <LandingContainer>
          <nav
            aria-label="Landing"
            className="flex h-20 items-center justify-between gap-6"
          >
            <a
              href="#top"
              className={`font-display inline-flex min-h-11 items-center text-xl font-semibold text-[#fafafa] ${focusClass}`}
            >
              Surface<span className="text-[#FF5F1F]">X</span>
            </a>
            <div className="hidden items-center gap-8 text-sm text-[#c4c4c4] md:flex">
              <a href="#demo" className={`inline-flex min-h-11 items-center hover:text-[#fafafa] ${focusClass}`}>Demo</a>
              <a href="#design" className={`inline-flex min-h-11 items-center hover:text-[#fafafa] ${focusClass}`}>Design</a>
              <a href="#build" className={`inline-flex min-h-11 items-center hover:text-[#fafafa] ${focusClass}`}>Build</a>
              <a href="#roadmap" className={`inline-flex min-h-11 items-center hover:text-[#fafafa] ${focusClass}`}>Roadmap</a>
            </div>
            <a
              href={landingLinks.github}
              target="_blank"
              rel="noreferrer"
              className={`${ghostBtnClass} px-5`}
            >
              GitHub
            </a>
          </nav>
        </LandingContainer>

        <LandingContainer className="flex min-h-[760px] flex-col justify-center pb-[60px]">
          <span className="mb-7 inline-flex self-start border border-[rgba(255,95,31,0.6)] px-3.5 py-1.5 text-[13px] text-[#FF5F1F]">
            Personal project
          </span>
          <h1 className="font-display m-0 mb-6 max-w-[780px] text-[40px] leading-[1.08] font-semibold tracking-[-0.02em] text-[#fafafa] sm:text-[54px] lg:text-[68px]">
            See your whole surface.
            <br />
            <span className="text-[#a3a3a3]">Touch it as little as possible.</span>
          </h1>
          <p className="m-0 mb-10 max-w-[560px] text-[17px] leading-[1.6] text-[#d0d0d0]">
            An attack surface scanner I built for authorized security
            programs. It maps subdomains, DNS, web services and ports, then
            shows what changed since the last scan.
          </p>
          <div className="flex flex-wrap gap-3.5">
            <a
              href={landingLinks.github}
              target="_blank"
              rel="noreferrer"
              className={primaryBtnClass}
            >
              View on GitHub
            </a>
            <a href="#demo" className={ghostBtnClass}>
              Watch demo
            </a>
          </div>
        </LandingContainer>
      </div>
    </header>
  )
}
