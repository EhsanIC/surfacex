import type { CSSProperties } from "react"
import Image from "next/image"

import { LandingContainer } from "@/components/molecules/landing-section"
import { landingLinks } from "@/lib/landing-content"

const focusClass =
  "focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-[#FF5F1F]"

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

const linkClass =
  `inline-flex items-center text-[14.5px] text-[#d8d8d8] transition-colors hover:text-[#FF5F1F] ${focusClass}`

export function LandingFooter() {
  return (
    <footer id="roadmap" className="relative z-10 scroll-mt-10 pt-[clamp(72px,9vw,128px)] pb-[clamp(56px,8vw,96px)]">
      <LandingContainer>
        <div
          data-reveal
          className="relative overflow-hidden rounded-[20px] border border-[#232323] bg-[#050505] px-[clamp(22px,5vw,48px)] pt-[clamp(40px,6vw,56px)] pb-[30px] min-[561px]:rounded-[28px]"
        >
          <Image
            src="/landing/footer.jpg"
            alt=""
            fill
            sizes="(max-width: 1200px) 100vw, 1200px"
            className="object-cover object-[50%_62%]"
          />
          <div
            aria-hidden="true"
            className="absolute inset-0 bg-[linear-gradient(180deg,rgba(3,3,3,0.45)_0%,rgba(3,3,3,0.12)_45%,rgba(3,3,3,0.55)_100%),linear-gradient(90deg,rgba(3,3,3,0.62)_0%,rgba(3,3,3,0.15)_55%,rgba(3,3,3,0.3)_100%)]"
          />
          <div className="relative z-[1]">
            <div className="grid grid-cols-2 gap-x-10 gap-y-9 min-[861px]:grid-cols-[2fr_1fr] min-[861px]:gap-y-10">
              <div className="col-span-2 min-[861px]:col-span-1">
                <div className="flex items-center gap-3 text-xl font-semibold text-[#fafafa]">
                  <span
                    aria-hidden="true"
                    style={radarMarkStyle}
                    className="inline-block h-[26px] w-[26px] shrink-0 bg-[#FF5F1F]"
                  />
                  SurfaceX
                </div>
                <div className="mt-[18px] flex gap-[18px]">
                  <a
                    href={landingLinks.github}
                    target="_blank"
                    rel="noreferrer"
                    aria-label="SurfaceX on GitHub"
                    className={`inline-flex text-[#fafafa] opacity-90 transition-all hover:text-[#FF5F1F] hover:opacity-100 ${focusClass}`}
                  >
                    <svg viewBox="0 0 24 24" width="19" height="19" fill="currentColor" aria-hidden="true">
                      <path d="M12 .297c-6.63 0-12 5.373-12 12 0 5.303 3.438 9.8 8.205 11.385.6.113.82-.258.82-.577 0-.285-.01-1.04-.015-2.04-3.338.724-4.042-1.61-4.042-1.61C4.422 18.07 3.633 17.7 3.633 17.7c-1.087-.744.084-.729.084-.729 1.205.084 1.838 1.236 1.838 1.236 1.07 1.835 2.809 1.305 3.495.998.108-.776.417-1.305.76-1.605-2.665-.3-5.466-1.332-5.466-5.93 0-1.31.465-2.38 1.235-3.22-.135-.303-.54-1.523.105-3.176 0 0 1.005-.322 3.3 1.23.96-.267 1.98-.399 3-.405 1.02.006 2.04.138 3 .405 2.28-1.552 3.285-1.23 3.285-1.23.645 1.653.24 2.873.12 3.176.765.84 1.23 1.91 1.23 3.22 0 4.61-2.805 5.625-5.475 5.92.42.36.81 1.096.81 2.22 0 1.606-.015 2.896-.015 3.286 0 .315.21.69.825.57C20.565 22.092 24 17.592 24 12.297c0-6.627-5.373-12-12-12" />
                    </svg>
                  </a>
                </div>
              </div>
              <nav className="flex flex-col gap-[13px]" aria-label="Links">
                <h3 className="m-0 mb-[5px] text-sm font-semibold text-[#fafafa]">
                  Links
                </h3>
                <a
                  href={landingLinks.github}
                  target="_blank"
                  rel="noreferrer"
                  className={linkClass}
                >
                  GitHub
                </a>
                <a href="#demo" className={linkClass}>
                  Demo
                </a>
                <a href="#" className={linkClass}>
                  Portfolio
                </a>
                <a href="#" className={linkClass}>
                  Other website
                </a>
              </nav>
            </div>

            <div
              aria-hidden="true"
              className="font-display mt-12 text-center text-[clamp(44px,9vw,104px)] leading-none tracking-[0.02em] whitespace-nowrap text-transparent select-none [-webkit-text-stroke:1px_rgba(255,255,255,0.22)]"
            >
              SurfaceX
            </div>

            <div className="flex flex-wrap justify-between gap-x-8 gap-y-2.5 border-t border-[rgba(255,255,255,0.16)] pt-6 text-[13px] text-[#a3a3a3]">
              <span>© 2026 SurfaceX. All rights reserved.</span>
              <span>For security testing you are authorized to perform.</span>
            </div>
          </div>
        </div>
      </LandingContainer>
    </footer>
  )
}
