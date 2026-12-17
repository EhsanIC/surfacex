"use client"

import { useEffect } from "react"

// Scroll-reveal for the landing page, ported from the design files'
// IntersectionObserver script. Adds .landing-js to <html> so the hidden
// [data-reveal] state only applies when this observer actually runs;
// without JS (or without IntersectionObserver) everything stays visible.
export function LandingReveal() {
  useEffect(() => {
    document.documentElement.classList.add("landing-js")
    const els = document.querySelectorAll("[data-reveal]")
    if (!("IntersectionObserver" in window)) {
      els.forEach((el) => el.classList.add("in"))
      return
    }
    const io = new IntersectionObserver(
      (entries) => {
        entries.forEach((entry) => {
          if (entry.isIntersecting) {
            entry.target.classList.add("in")
            io.unobserve(entry.target)
          }
        })
      },
      { threshold: 0.12 }
    )
    els.forEach((el) => io.observe(el))
    return () => io.disconnect()
  }, [])

  return null
}
