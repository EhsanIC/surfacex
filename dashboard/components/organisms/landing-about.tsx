import type { CSSProperties } from "react"

import { LandingContainer } from "@/components/molecules/landing-section"
import { LiveArt, PassiveArt, ScopeArt } from "./landing-about-art"

const diffRows = [
  { host: "app.target.com", pill: "NEW HOST", orange: true, delay: "0s", opacity: 1 },
  { host: "api.target.com:8443", pill: "NEW PORT", orange: true, delay: ".55s", opacity: 1 },
  { host: "staging.target.com", pill: "CERT CHANGED", orange: false, delay: "1.1s", opacity: 0.55 },
] as const

const cardClass =
  "relative flex min-w-0 flex-col overflow-hidden border border-[#232323] bg-[rgba(10,10,10,0.85)] p-6 transition-colors duration-500 hover:border-[#363636] md:p-8"
const visClass =
  "relative flex w-full flex-1 items-center justify-center min-h-[200px] max-[560px]:min-h-0 lg:min-h-[238px]"
const txtTitleClass = "m-0 text-[21px] font-medium text-[#fafafa]"
const txtBodyClass =
  "mx-auto mt-2 max-w-[44ch] text-[15px] leading-[1.6] text-[#a3a3a3]"

export function LandingAbout() {
  return (
    <section id="features" className="relative z-10 scroll-mt-10 pt-[clamp(72px,9vw,128px)]">
      <LandingContainer>
        <div data-reveal className="mx-auto mb-11 max-w-[680px] text-center">
          <h2 className="m-0 mb-3.5 text-[clamp(27px,4.5vw,38px)] leading-[1.15] font-medium text-[#fafafa]">
            About SurfaceX Passive recon
          </h2>
          <p className="mx-auto m-0 max-w-[560px] text-[clamp(15px,2.2vw,17px)] leading-[1.6] text-[#a3a3a3]">
            SurfaceX finds subdomains, resolves DNS, probes live HTTP
            services and shows what changed since the last scan. Every
            result is checked against the program’s scope.
          </p>
        </div>

        <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
          <article data-reveal className={`${cardClass} lg:col-span-6`}>
            <div className={visClass}>
              <PassiveArt />
            </div>
            <div className="pt-6 text-center">
              <h3 className={txtTitleClass}>Passive discovery</h3>
              <p className={txtBodyClass}>
                Subdomains from nine third-party sources, with nothing sent
                to the target.
              </p>
            </div>
          </article>

          <article
            data-reveal
            style={{ "--d": ".12s" } as CSSProperties}
            className={`${cardClass} lg:col-span-6`}
          >
            <div className={visClass}>
              <LiveArt />
            </div>
            <div className="pt-6 text-center">
              <h3 className={txtTitleClass}>Live probing</h3>
              <p className={txtBodyClass}>
                Status, title, technology and TLS certificate, at a low
                request rate.
              </p>
            </div>
          </article>

          <article data-reveal className={`${cardClass} lg:col-span-5`}>
            <div className={visClass}>
              <div className="flex w-full max-w-[420px] flex-col gap-3 border border-[#232323] bg-[#060606] p-4">
                <div className="flex items-center justify-between font-mono text-xs text-[#8a8a8a]">
                  <span>since last scan</span>
                  <span className="inline-block border border-[rgba(255,95,31,0.6)] bg-[rgba(255,95,31,0.08)] px-2.5 py-0.5 text-xs whitespace-nowrap text-[#FF5F1F]">
                    3 NEW
                  </span>
                </div>
                {diffRows.map((row) => (
                  <div
                    key={row.host}
                    className="diffrow flex min-w-0 items-center gap-3"
                    style={{ animationDelay: row.delay, opacity: row.opacity }}
                  >
                    <span className="flex h-7 w-7 shrink-0 items-center justify-center border border-[#262626] bg-[#161616] font-mono text-[15px] text-[#FF5F1F]">
                      +
                    </span>
                    <div className="flex min-w-0 flex-1 items-center justify-between gap-3 border border-[#262626] bg-[rgba(255,255,255,0.02)] px-3.5 py-[11px] font-mono text-[13px] text-[#cfcfcf]">
                      <span className="min-w-0 overflow-hidden text-ellipsis whitespace-nowrap">
                        {row.host}
                      </span>
                      <span
                        className={`inline-block px-2.5 py-0.5 text-xs whitespace-nowrap ${
                          row.orange
                            ? "border border-[rgba(255,95,31,0.6)] bg-[rgba(255,95,31,0.08)] text-[#FF5F1F]"
                            : "border border-[#333333] text-[#cfcfcf]"
                        }`}
                      >
                        {row.pill}
                      </span>
                    </div>
                  </div>
                ))}
              </div>
            </div>
            <div className="pt-6 text-center">
              <h3 className={txtTitleClass}>Change tracking</h3>
              <p className={txtBodyClass}>
                See what is new since the last scan, not everything. The
                first run sets a quiet baseline.
              </p>
            </div>
          </article>

          <article
            data-reveal
            style={{ "--d": ".12s" } as CSSProperties}
            className={`${cardClass} lg:col-span-7`}
          >
            <div className={visClass}>
              <ScopeArt />
            </div>
            <div className="pt-6 text-center">
              <h3 className={txtTitleClass}>Scope control</h3>
              <p className={txtBodyClass}>
                Every result is checked against the program’s scope.
                Anything outside it is never stored or scanned.
              </p>
            </div>
          </article>
        </div>
      </LandingContainer>
    </section>
  )
}
