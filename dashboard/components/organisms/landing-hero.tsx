import type { CSSProperties } from "react"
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

const radarMarkStyle: CSSProperties = {
  WebkitMaskImage: "url(/landing/radar-96.png)",
  maskImage: "url(/landing/radar-96.png)",
  WebkitMaskSize: "contain",
  maskSize: "contain",
  WebkitMaskRepeat: "no-repeat",
  maskRepeat: "no-repeat",
  WebkitMaskPosition: "center",
  maskPosition: "center",
}

const termPorts: Array<{ label: string; value: string; plain?: boolean }> = [
  { label: "PORT 80", value: "OPEN (HTTP)" },
  { label: "PORT 443", value: "OPEN (HTTPS)" },
  { label: "PORT 22", value: "NOT SCANNED", plain: true },
  { label: "PORT 3306", value: "NOT SCANNED", plain: true },
]

export function LandingHero() {
  return (
    <header id="top" className="relative">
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
              className={`inline-flex min-h-11 items-center gap-3 text-xl font-semibold text-[#fafafa] ${focusClass}`}
            >
              <span
                aria-hidden
                style={radarMarkStyle}
                className="inline-block h-[26px] w-[26px] shrink-0 bg-[#FF5F1F]"
              />
              <span>
                Surface<span className="text-[#FF5F1F]">X</span>
              </span>
            </a>
            <div className="hidden items-center gap-8 text-sm text-[#c4c4c4] md:flex">
              <a href="#demo" className={`inline-flex min-h-11 items-center hover:text-[#fafafa] ${focusClass}`}>Demo</a>
              <a href="#safety" className={`inline-flex min-h-11 items-center hover:text-[#fafafa] ${focusClass}`}>Safety</a>
              <a href="#how" className={`inline-flex min-h-11 items-center hover:text-[#fafafa] ${focusClass}`}>How it works</a>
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

        <LandingContainer className="flex flex-col items-center pt-16 pb-10 text-center md:pt-24">
          <h1 className="font-display m-0 mb-7 max-w-[900px] text-[clamp(36px,9vw,64px)] leading-[1.1] font-semibold tracking-[-0.02em] text-[#fafafa]">
            SurfaceX passive recon
            <br />
            <span className="bg-[linear-gradient(90deg,#FF5F1F,#FFB36B)] bg-clip-text text-transparent">
              and info gathering
            </span>
          </h1>
          <p className="m-0 mb-8 max-w-[640px] text-[clamp(16px,2.6vw,19px)] leading-[1.6] text-[#e0e0e0]">
            <span className="text-[#FF5F1F]">|</span> Subdomains{" "}
            <span className="text-[#FF5F1F]">|</span> DNS{" "}
            <span className="text-[#FF5F1F]">|</span> HTTP{" "}
            <span className="text-[#FF5F1F]">|</span> Ports{" "}
            <span className="text-[#FF5F1F]">|</span>
            <br />
            Automated recon that watches your targets and shows what changed
          </p>
          <div className="mb-12 flex w-full flex-wrap justify-center gap-3.5">
            <a href="#demo" className={primaryBtnClass}>
              Watch demo
            </a>
            <a
              href={landingLinks.github}
              target="_blank"
              rel="noreferrer"
              className={ghostBtnClass}
            >
              GitHub
            </a>
          </div>

          <div
            data-reveal
            className="w-full max-w-[780px] overflow-hidden border border-[#262626] bg-[#050505] text-left font-mono"
          >
            <div className="relative flex items-center gap-2 border-b border-[#202020] px-[18px] py-3.5">
              <span className="h-[13px] w-[13px] shrink-0 rounded-full bg-[#ff5f57]" />
              <span className="h-[13px] w-[13px] shrink-0 rounded-full bg-[#febc2e]" />
              <span className="h-[13px] w-[13px] shrink-0 rounded-full bg-[#FF5F1F]" />
              <span className="pointer-events-none absolute inset-0 flex items-center justify-center text-xs text-[#8a8a8a]">
                surfacex@recon: ~
              </span>
            </div>
            <div className="p-5 text-[clamp(12.5px,3.4vw,15px)] leading-[1.7] text-[#b8b8b8] md:p-7 [overflow-wrap:anywhere]">
              <div className="mb-2 text-[#fafafa]">
                <span className="text-[#FF5F1F]">surfacex@recon</span>
                <span className="text-[#8a8a8a]">:~$</span> surfacex scan
                --program=demo --stages=passive,dns,http
              </div>
              <div>[+] Checking scope...</div>
              <div>
                [+] Enumerating subdomains...{" "}
                <span className="text-[#FF5F1F]">DONE</span>
              </div>
              <div>
                [+] Resolving DNS...{" "}
                <span className="text-[#FF5F1F]">DONE</span>
              </div>
              <div>[+] Probing HTTP services at a low rate...</div>
              <div className="my-5 grid grid-cols-2 gap-x-3 gap-y-2 border-y border-dashed border-[#2a2a2a] py-4 text-xs text-[#8a8a8a] md:grid-cols-4">
                {termPorts.map((port) => (
                  <span key={port.label} className="contents">
                    <span>{port.label}</span>
                    <span
                      className={`text-right md:text-left ${port.plain ? "text-[#8a8a8a]" : "text-[#FF5F1F]"}`}
                    >
                      {port.value}
                    </span>
                  </span>
                ))}
              </div>
              <div>
                <span className="text-[#FF5F1F]">surfacex@recon</span>
                <span className="text-[#8a8a8a]">:~$</span> surfacex diff
                --since=last-scan <span className="term-cursor" />
              </div>
            </div>
          </div>
        </LandingContainer>
      </div>
    </header>
  )
}
