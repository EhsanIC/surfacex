"use client"

import { useEffect } from "react"

// Scroll-reveal for the landing page, ported from the design files'
// IntersectionObserver script. Adds .landing-js to <html> so the hidden
// [data-reveal] state only applies when this observer actually runs;
// without JS (or without IntersectionObserver) everything stays visible.
// Also builds the desktop hub wires (.sx-hub__port -> radar core) and
// positions the timeline spine between the first/last node centers,
// matching the desktop design file's script.
export function LandingReveal() {
  useEffect(() => {
    document.documentElement.classList.add("landing-js")
    let disposed = false
    let raf = 0
    let resizeTimer: ReturnType<typeof setTimeout> | undefined
    let buildTimer: ReturnType<typeof setTimeout> | undefined

    const relPos = (el: HTMLElement, ancestor: HTMLElement) => {
      let x = 0
      let y = 0
      let node: HTMLElement | null = el
      while (node && node !== ancestor) {
        x += node.offsetLeft || 0
        y += node.offsetTop || 0
        node = node.offsetParent as HTMLElement | null
      }
      return { x, y }
    }

    const placeTl = () => {
      const tl = document.querySelector<HTMLElement>("[data-landing-tl]")
      if (!tl) return
      const line = tl.querySelector<HTMLElement>("[data-landing-tl-line]")
      const nodes = tl.querySelectorAll<HTMLElement>("[data-landing-tl-node]")
      if (!line || nodes.length < 2) return
      const tr = tl.getBoundingClientRect()
      if (!tr.height) return
      const first = nodes[0].getBoundingClientRect()
      const last = nodes[nodes.length - 1].getBoundingClientRect()
      const top = first.top + first.height / 2 - tr.top
      const bottom = last.top + last.height / 2 - tr.top
      line.style.top = `${top}px`
      line.style.bottom = `${tr.height - bottom}px`
    }

    const buildWires = (): boolean => {
      const hub = document.querySelector<HTMLElement>(".sx-hub")
      const wires = document.getElementById("sxHubWires")
      const orb = document.querySelector<HTMLElement>(".sx-corebadge")
      if (!hub || !wires || !orb) return false
      while (wires.firstChild) wires.removeChild(wires.firstChild)
      const hw = hub.offsetWidth
      const hh = hub.offsetHeight
      if (!hw || window.matchMedia("(max-width: 1024px)").matches) return false
      wires.setAttribute("viewBox", `0 0 ${hw} ${hh}`)
      const oc = relPos(orb, hub)
      const cx = oc.x + orb.offsetWidth / 2
      const cy = oc.y + orb.offsetHeight / 2
      const r = orb.offsetWidth / 2
      const NS = "http://www.w3.org/2000/svg"
      const ports = hub.querySelectorAll<HTMLElement>(".sx-hub__port")
      ports.forEach((port, i) => {
        if (!port.offsetWidth) return
        const pp = relPos(port, hub)
        const x1 = pp.x + port.offsetWidth / 2
        const y1 = pp.y + port.offsetHeight / 2
        const dx = x1 - cx
        const dy = y1 - cy
        const dist = Math.sqrt(dx * dx + dy * dy) || 1
        const x2 = cx + (dx / dist) * (r + 3)
        const y2 = cy + (dy / dist) * (r + 3)
        const c1x = x1 + (cx - x1) * 0.42
        const c2x = cx - (cx - x1) * 0.42
        const d = `M${x1} ${y1} C${c1x} ${y1}, ${c2x} ${y2}, ${x2} ${y2}`
        const base = document.createElementNS(NS, "path")
        base.setAttribute("d", d)
        base.setAttribute("class", "sx-hw")
        wires.appendChild(base)
        const pulse = document.createElementNS(NS, "path") as SVGPathElement
        pulse.setAttribute("d", d)
        pulse.setAttribute("class", "sx-hw-pulse")
        pulse.setAttribute("pathLength", "100")
        pulse.style.animationDelay = `${i * 0.85}s`
        wires.appendChild(pulse)
      })
      return wires.childNodes.length > 0
    }

    const rebuild = () => {
      if (disposed) return
      placeTl()
      buildWires()
    }

    placeTl()
    let tries = 0
    const tryBuild = () => {
      if (disposed) return
      if (buildWires()) return
      if (tries++ < 600) raf = requestAnimationFrame(tryBuild)
    }
    tryBuild()

    const els = document.querySelectorAll("[data-reveal]")
    let io: IntersectionObserver | undefined
    if (!("IntersectionObserver" in window)) {
      els.forEach((el) => el.classList.add("in"))
      rebuild()
    } else {
      io = new IntersectionObserver(
        (entries) => {
          entries.forEach((entry) => {
            if (entry.isIntersecting) {
              entry.target.classList.add("in")
              io?.unobserve(entry.target)
              if (entry.target.classList.contains("sx-hub")) {
                rebuild()
                buildTimer = setTimeout(rebuild, 1150)
              }
            }
          })
        },
        { threshold: 0.12 }
      )
      els.forEach((el) => io?.observe(el))
    }

    const onResize = () => {
      clearTimeout(resizeTimer)
      resizeTimer = setTimeout(rebuild, 120)
    }
    window.addEventListener("resize", onResize)
    window.addEventListener("load", rebuild)
    if (document.fonts?.ready) {
      document.fonts.ready.then(rebuild).catch(() => {})
    }

    return () => {
      disposed = true
      cancelAnimationFrame(raf)
      clearTimeout(resizeTimer)
      clearTimeout(buildTimer)
      io?.disconnect()
      window.removeEventListener("resize", onResize)
      window.removeEventListener("load", rebuild)
    }
  }, [])

  return null
}
