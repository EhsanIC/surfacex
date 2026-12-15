/* eslint-disable @typescript-eslint/no-explicit-any */
"use client"

import { useEffect } from "react"

import { landingCss, landingMarkup } from "@/lib/landing-html"

// Verbatim port of design/landing_pgae.html as the home page component:
// same markup (lib/landing-html.ts, extracted unchanged), same CSS, same
// GSAP / ScrollTrigger / Lenis / Three.js / Iconify behavior. The only
// substitutions are platform-level: the Tailwind browser CDN is dropped
// (this project compiles the same utilities) and the module script runs
// from useEffect instead of a <script type="module"> tag.

const CDN_SCRIPTS = [
  "https://cdnjs.cloudflare.com/ajax/libs/gsap/3.12.5/gsap.min.js",
  "https://cdnjs.cloudflare.com/ajax/libs/gsap/3.12.5/ScrollTrigger.min.js",
  "https://unpkg.com/@studio-freight/lenis@1.0.39/dist/lenis.min.js",
  "https://code.iconify.design/iconify-icon/1.0.7/iconify-icon.min.js",
]

function loadScript(src: string): Promise<void> {
  return new Promise((resolve, reject) => {
    const existing = document.querySelector(`script[src="${src}"]`)
    if (existing) {
      resolve()
      return
    }
    const script = document.createElement("script")
    script.src = src
    script.async = true
    script.onload = () => resolve()
    script.onerror = () => reject(new Error(`Failed to load ${src}`))
    document.head.appendChild(script)
  })
}

export function LandingTemplate() {
  useEffect(() => {
    let cancelled = false
    let lenisInstance: any
    let rafId = 0
    let rendererRef: any

    async function init() {
      // External dependencies (same CDNs as the original page).
      await Promise.all(CDN_SCRIPTS.map(loadScript))
      const THREE: any = await new Function("u", "return import(u)")(
        "https://esm.sh/three@0.160.0"
      )
      if (cancelled) return

      const gsap: any = (window as any).gsap
      const ScrollTrigger: any = (window as any).ScrollTrigger
      const Lenis: any = (window as any).Lenis
      if (!gsap || !ScrollTrigger || !Lenis) return

      /*
       * ==========================================
       * 1. THEME / CONSTANTS CONFIGURATION
       * ==========================================
       */
      const isReducedMotion = window.matchMedia(
        "(prefers-reduced-motion: reduce)"
      ).matches

      const CONFIG = {
        scrollDistance: "+=3800",
        scrubSmoothing: 1,
        particleCount: 12000,
        particleSize: 1.5,
        spread: 2500,
        orbRadius: 280,
        cameraZStart: 600,
        cameraZEnd: 150,
        idleRotationSpeed: isReducedMotion ? 0.0001 : 0.0008,
        scrollRotationFactor: isReducedMotion ? 0 : 0.5,
      }

      const state = {
        scrollProgress: 0,
        targetProgress: 0,
      }

      // Custom Brand Color Set - Update these hex codes to match your logo variations
      const THEMES = [
        { id: "#pinned-stage", bg: "#030303", accent: "#FF5F1F", border: "#1e1e1e", panel: "rgba(20, 20, 20, 0.4)" },
        { id: "#manifesto", bg: "#050508", accent: "#E6551C", border: "#1a1c23", panel: "rgba(15, 20, 30, 0.4)" },
        { id: "#overview", bg: "#02040a", accent: "#FF5F1F", border: "#161b22", panel: "rgba(10, 15, 25, 0.4)" },
        { id: "#interface", bg: "#000000", accent: "#CC4C18", border: "#171717", panel: "rgba(15, 15, 15, 0.4)" },
        { id: "#modules", bg: "#05030a", accent: "#FF5F1F", border: "#201633", panel: "rgba(20, 15, 35, 0.4)" },
        { id: "#pricing", bg: "#020202", accent: "#FF5F1F", border: "#111111", panel: "rgba(10, 10, 10, 0.4)" },
        { id: "#access", bg: "#000000", accent: "#FF5F1F", border: "#1a1a1a", panel: "rgba(15, 15, 15, 0.4)" },
      ]

      /*
       * ==========================================
       * 2. WEBGL SUBSYSTEM (Three.js)
       * ==========================================
       */
      let scene: any, camera: any, particles: any
      const webglState: any = {
        fieldPositions: null,
        orbPositions: null,
      }

      const themeProxy = {
        bg: new THREE.Color(THEMES[0].bg),
        accent: new THREE.Color(THEMES[0].accent),
      }

      function initWebGL() {
        const container = document.getElementById("webgl-container")
        if (!container) return

        scene = new THREE.Scene()
        scene.fog = new THREE.FogExp2(themeProxy.bg.getHex(), 0.0015)
        scene.background = themeProxy.bg

        camera = new THREE.PerspectiveCamera(
          60,
          window.innerWidth / window.innerHeight,
          1,
          3000
        )
        camera.position.z = CONFIG.cameraZStart

        const renderer = new THREE.WebGLRenderer({
          antialias: false,
          powerPreference: "high-performance",
        })
        rendererRef = renderer
        renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2))
        renderer.setSize(window.innerWidth, window.innerHeight)
        container.appendChild(renderer.domElement)

        initParticles()
        window.addEventListener("resize", resizeWebGL)
        renderWebGL()
      }

      function initParticles() {
        const geometry = new THREE.BufferGeometry()
        const vertices = new Float32Array(CONFIG.particleCount * 3)

        webglState.fieldPositions = new Float32Array(CONFIG.particleCount * 3)
        webglState.orbPositions = new Float32Array(CONFIG.particleCount * 3)

        for (let i = 0; i < CONFIG.particleCount; i++) {
          webglState.fieldPositions[i * 3] = (Math.random() - 0.5) * CONFIG.spread
          webglState.fieldPositions[i * 3 + 1] = (Math.random() - 0.5) * CONFIG.spread
          webglState.fieldPositions[i * 3 + 2] = (Math.random() - 0.5) * CONFIG.spread

          const u = Math.random()
          const v = Math.random()
          const theta = 2 * Math.PI * u
          const phi = Math.acos(2 * v - 1)
          const r = CONFIG.orbRadius * Math.cbrt(Math.random())

          webglState.orbPositions[i * 3] = r * Math.sin(phi) * Math.cos(theta)
          webglState.orbPositions[i * 3 + 1] = r * Math.sin(phi) * Math.sin(theta)
          webglState.orbPositions[i * 3 + 2] = r * Math.cos(phi)

          vertices[i * 3] = webglState.orbPositions[i * 3]
          vertices[i * 3 + 1] = webglState.orbPositions[i * 3 + 1]
          vertices[i * 3 + 2] = webglState.orbPositions[i * 3 + 2]
        }

        geometry.setAttribute("position", new THREE.BufferAttribute(vertices, 3))

        const material = new THREE.PointsMaterial({
          color: themeProxy.accent,
          size: CONFIG.particleSize,
          sizeAttenuation: true,
          transparent: true,
          opacity: 0.6,
          blending: THREE.AdditiveBlending,
          depthWrite: false,
        })

        particles = new THREE.Points(geometry, material)
        scene.add(particles)
      }

      function resizeWebGL() {
        if (!camera || !rendererRef) return
        camera.aspect = window.innerWidth / window.innerHeight
        camera.updateProjectionMatrix()
        rendererRef.setSize(window.innerWidth, window.innerHeight)
      }

      function renderWebGL() {
        rafId = requestAnimationFrame(renderWebGL)

        state.scrollProgress += (state.targetProgress - state.scrollProgress) * 0.05

        const p = state.scrollProgress
        const t = Math.max(0, Math.min(1, (p - 0.15) / (0.75 - 0.15)))
        const smooth = t * t * (3 - 2 * t)

        let orbMix = 0.8 * (1 - smooth)
        orbMix = Math.max(orbMix, 0.12)

        const positions = particles.geometry.attributes.position.array
        const field = webglState.fieldPositions
        const orb = webglState.orbPositions

        for (let i = 0; i < positions.length; i++) {
          positions[i] = field[i] + (orb[i] - field[i]) * orbMix
        }
        particles.geometry.attributes.position.needsUpdate = true

        if (!isReducedMotion) {
          camera.position.z =
            CONFIG.cameraZStart -
            (CONFIG.cameraZStart - CONFIG.cameraZEnd) * state.scrollProgress
          scene.fog.density = 0.0015 + state.scrollProgress * 0.0005

          const dynamicRotation = CONFIG.idleRotationSpeed + p * 0.001
          particles.rotation.y += dynamicRotation
          particles.rotation.x = state.scrollProgress * CONFIG.scrollRotationFactor
        } else {
          particles.rotation.y += CONFIG.idleRotationSpeed
        }

        rendererRef.render(scene, camera)
      }

      /*
       * ==========================================
       * 3. SCROLL, NAVIGATION & THEME CONTROLLER
       * ==========================================
       */
      function initScroll() {
        const lenis = new Lenis({
          duration: 2.1,
          easing: (t: number) => Math.min(1, 1.001 - Math.pow(2, -10 * t)),
          direction: "vertical",
          gestureDirection: "vertical",
          smooth: !isReducedMotion,
          smoothTouch: false,
          touchMultiplier: 1.05,
          wheelMultiplier: 0.75,
        })
        lenisInstance = lenis
        // Inline onclick handlers in the verbatim markup call lenis.scrollTo(…).
        ;(window as any).lenis = lenis

        lenis.on("scroll", ScrollTrigger.update)
        gsap.ticker.add((time: number) => {
          lenis.raf(time * 1000)
        })
        gsap.ticker.lagSmoothing(0)

        document.querySelectorAll<HTMLAnchorElement>('a[href^="#"]').forEach((anchor) => {
          anchor.addEventListener("click", function (this: HTMLAnchorElement, e: Event) {
            e.preventDefault()
            lenis.scrollTo(this.getAttribute("href"), { offset: 0, duration: 1.8 })
          })
        })
      }

      function applyTheme(theme: (typeof THEMES)[number]) {
        gsap.to(document.documentElement, {
          "--bg": theme.bg,
          "--accent": theme.accent,
          "--border": theme.border,
          "--panel": theme.panel,
          duration: 1.2,
          ease: "power2.out",
        })

        const targetBg = new THREE.Color(theme.bg)
        const targetAccent = new THREE.Color(theme.accent)

        gsap.to(themeProxy.bg, {
          r: targetBg.r,
          g: targetBg.g,
          b: targetBg.b,
          duration: 1.2,
          onUpdate: () => {
            scene.background.copy(themeProxy.bg)
            scene.fog.color.copy(themeProxy.bg)
          },
        })

        gsap.to(themeProxy.accent, {
          r: targetAccent.r,
          g: targetAccent.g,
          b: targetAccent.b,
          duration: 1.2,
          onUpdate: () => {
            particles.material.color.copy(themeProxy.accent)
          },
        })
      }

      function initThemesAndNav() {
        const navLinks = document.querySelectorAll(".nav-link")

        THEMES.forEach((theme, index) => {
          ScrollTrigger.create({
            trigger: theme.id,
            start: "top 50%",
            end: "bottom 50%",
            onEnter: () => applyTheme(theme),
            onEnterBack: () => applyTheme(theme),
          })

          if (index > 0) {
            ScrollTrigger.create({
              trigger: theme.id,
              start: "top center",
              end: "bottom center",
              onToggle: (self: any) => {
                if (self.isActive && navLinks[index - 1]) {
                  navLinks.forEach((l) => l.classList.remove("is-active"))
                  navLinks[index - 1].classList.add("is-active")
                }
              },
            })
          }
        })
      }

      function initHeroLoad() {
        gsap.to("#phase-1-content .line-content", {
          yPercent: 0,
          duration: 1.1,
          stagger: 0.15,
          ease: "power3.out",
          delay: 0.2,
        })
        gsap.to("#ui-top, #ui-bottom", {
          opacity: 1,
          y: 0,
          duration: 1,
          ease: "power2.out",
          delay: 0.5,
        })
        gsap.to("#hero-descriptor, #hero-ctas", {
          opacity: 1,
          y: 0,
          duration: 1,
          stagger: 0.1,
          ease: "power2.out",
          delay: 0.8,
        })
      }

      function initScrollTimeline() {
        gsap.set(".feature-card", { opacity: 0 })

        const tl = gsap.timeline({
          scrollTrigger: {
            trigger: "#pinned-stage",
            start: "top top",
            end: CONFIG.scrollDistance,
            pin: true,
            scrub: isReducedMotion ? true : CONFIG.scrubSmoothing,
            onUpdate: (self: any) => {
              state.targetProgress = self.progress
              gsap.set("#scroll-progress", { scaleY: self.progress })
            },
          },
        })

        // PHASE 2: Forward Push (Initiates fading out Phase 1 gracefully on scroll)
        tl.to(
          "#phase-1-content",
          { opacity: 0, y: -40, filter: "blur(8px)", duration: 1, ease: "power2.inOut", pointerEvents: "none" },
          0.1
        )
          .to(
            "#phase-2-content",
            { opacity: 1, scale: 1, filter: "blur(0px)", duration: 1.2, ease: "power2.out", pointerEvents: "auto" },
            0.5
          )
          .to("#phase-2-scanline", { opacity: 0.35, duration: 0.2, ease: "power1.inOut" }, 0.6)
          .to("#phase-2-scanline", { top: "110%", duration: 1.2, ease: "linear" }, 0.6)
          .to("#phase-2-scanline", { opacity: 0, duration: 0.2, ease: "power1.inOut" }, 1.6)

        // PHASE 3: Content Emergence
        tl.to(
          "#phase-2-content",
          { opacity: 0, y: -40, filter: "blur(8px)", duration: 1, ease: "power2.inOut", pointerEvents: "none" },
          1.7
        )
          .to(
            "#phase-3-content",
            { opacity: 1, duration: 0.8, ease: "power2.out", pointerEvents: "auto" },
            1.8
          )
          .to("#phase-3-intro", { opacity: 1, y: 0, duration: 0.8, ease: "power3.out" }, 1.9)
          .fromTo(
            ".feature-card",
            { opacity: 0, y: 30, scale: 0.94, filter: "blur(12px)", rotateX: 6 },
            { opacity: 1, y: 0, scale: 1, filter: "blur(0px)", rotateX: 0, stagger: 0.18, duration: 1.2, ease: "power3.out" },
            2.1
          )

        // Hold Cards
        tl.to(".feature-card", { y: -15, duration: 1.8, ease: "none" }, 3.3)

        // Extra Hold
        tl.to({}, { duration: 0.4 }, 5.1)

        // PHASE 4: Bridge Moment
        tl.to(
          "#phase-3-content",
          { opacity: 0, y: -40, filter: "blur(8px)", duration: 1, ease: "power2.inOut", pointerEvents: "none" },
          5.5
        )
          .to(
            "#bridge-content",
            { opacity: 1, y: 0, filter: "blur(0px)", duration: 1.2, ease: "power3.out", pointerEvents: "auto" },
            5.8
          )
          .to(
            ".bridge-stagger",
            { opacity: 1, y: 0, duration: 1, stagger: 0.15, ease: "power3.out" },
            5.9
          )

        // PHASE 5: Exit
        tl.to(
          "#bridge-content, #ui-top, #ui-bottom",
          { opacity: 0, y: -20, filter: "blur(4px)", duration: 1, ease: "power2.inOut" },
          7.6
        )
      }

      function initTypographyReveals() {
        document.querySelectorAll(".reveal-text").forEach((text) => {
          gsap.fromTo(
            text,
            { yPercent: 120, opacity: 0 },
            {
              yPercent: 0,
              opacity: 1,
              duration: 0.9,
              ease: "power3.out",
              scrollTrigger: {
                trigger: text.closest(".reveal-block"),
                start: "top 85%",
              },
            }
          )
        })

        document.querySelectorAll(".reveal-block").forEach((block) => {
          gsap.fromTo(
            block.querySelectorAll(".reveal-item"),
            { y: 30, opacity: 0 },
            {
              y: 0,
              opacity: 1,
              duration: 0.9,
              stagger: 0.15,
              ease: "power3.out",
              scrollTrigger: {
                trigger: block,
                start: "top 80%",
              },
            }
          )
        })
      }

      /*
       * ==========================================
       * 4. BOOTSTRAP
       * ==========================================
       */
      initWebGL()
      initScroll()
      initThemesAndNav()
      initHeroLoad()
      initScrollTimeline()
      initTypographyReveals()

      return () => {
        window.removeEventListener("resize", resizeWebGL)
        if (rafId) cancelAnimationFrame(rafId)
        ScrollTrigger.getAll().forEach((trigger: any) => trigger.kill())
        lenisInstance?.destroy?.()
        rendererRef?.domElement?.remove?.()
        rendererRef?.dispose?.()
        delete (window as any).lenis
      }
    }

    let cleanup: (() => void) | undefined
    init()
      .then((fn) => {
        cleanup = fn
        if (cancelled) cleanup?.()
      })
      .catch((error) => {
        // CDN unavailable: the static markup still renders without motion.
        console.error("[landing] failed to initialise", error)
      })

    return () => {
      cancelled = true
      cleanup?.()
    }
  }, [])

  return (
    <div className="antialiased selection:bg-[var(--accent)]/30 selection:text-[var(--fg)]">
      <link rel="preconnect" href="https://fonts.googleapis.com" />
      <link rel="preconnect" href="https://fonts.gstatic.com" crossOrigin="" />
      <link
        href="https://fonts.googleapis.com/css2?family=Orbitron:wght@400;500;600&family=Sarpanch:wght@400;500;600&display=swap"
        rel="stylesheet"
      />
      <style>{landingCss}</style>
      <div dangerouslySetInnerHTML={{ __html: landingMarkup }} />
    </div>
  )
}
