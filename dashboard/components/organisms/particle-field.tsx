/* eslint-disable @typescript-eslint/no-explicit-any */
"use client"

import { useEffect, useRef } from "react"

// Fixed full-viewport Three.js particle field behind all landing content
// (z-index 2: above the hero image layer, below the text at z-10).
// ~12,000 orange points; scroll progress maps to camera z (600 → 150)
// with lerped smoothing (0.05) and a slow cloud rotation. Opacity fades
// toward the bottom of the page so lower sections stay readable.
// prefers-reduced-motion: single static frame, no rotation or mapping.
// Three.js is dynamically imported on the client only, from the vendored
// build in lib/three.module.js — so the build never depends on the
// `three` package being present in node_modules.

const PARTICLE_COUNT = 12000
const PARTICLE_SIZE = 1.5
const SPREAD = 2500
const CAMERA_Z_START = 600
const CAMERA_Z_END = 150

export function ParticleField() {
  const mountRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    const mount = mountRef.current
    if (!mount) return

    let cancelled = false
    let frameId = 0
    let renderer: any
    let geometry: any
    let material: any
    let onResize: (() => void) | undefined

    async function init() {
      const THREE: any = await import("../../lib/three.module.js")
      if (cancelled || !mountRef.current) return

      const reducedMotion = window.matchMedia(
        "(prefers-reduced-motion: reduce)"
      ).matches

      const scene = new THREE.Scene()
      scene.fog = new THREE.FogExp2(0x030303, 0.0015)

      const camera = new THREE.PerspectiveCamera(
        60,
        window.innerWidth / window.innerHeight,
        1,
        3000
      )
      camera.position.z = CAMERA_Z_START

      renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true })
      renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2))
      renderer.setSize(window.innerWidth, window.innerHeight)
      mountRef.current.appendChild(renderer.domElement)

      // Points fill the volume in front of the camera (z from just ahead
      // of the start position back to -1400) so the field reads at design
      // density instead of half the cloud sitting behind the camera.
      const positions = new Float32Array(PARTICLE_COUNT * 3)
      for (let i = 0; i < PARTICLE_COUNT; i++) {
        positions[i * 3] = (Math.random() - 0.5) * (SPREAD * 0.88)
        positions[i * 3 + 1] = (Math.random() - 0.5) * (SPREAD * 0.64)
        positions[i * 3 + 2] = -Math.random() * 1400
      }
      geometry = new THREE.BufferGeometry()
      geometry.setAttribute(
        "position",
        new THREE.BufferAttribute(positions, 3)
      )

      material = new THREE.PointsMaterial({
        color: 0xff5f1f,
        size: PARTICLE_SIZE,
        sizeAttenuation: true,
        transparent: true,
        opacity: 0.6,
        blending: THREE.AdditiveBlending,
        depthWrite: false,
      })

      const points = new THREE.Points(geometry, material)
      scene.add(points)

      onResize = () => {
        camera.aspect = window.innerWidth / window.innerHeight
        camera.updateProjectionMatrix()
        renderer?.setSize(window.innerWidth, window.innerHeight)
        if (reducedMotion) renderer?.render(scene, camera)
      }
      window.addEventListener("resize", onResize)

      if (reducedMotion) {
        renderer.render(scene, camera)
        return
      }

      let progress = 0
      const tick = () => {
        frameId = requestAnimationFrame(tick)

        const maxScroll = document.documentElement.scrollHeight - window.innerHeight
        const target =
          maxScroll > 0 ? Math.min(1, Math.max(0, window.scrollY / maxScroll)) : 0
        progress += (target - progress) * 0.05

        camera.position.z =
          CAMERA_Z_START - (CAMERA_Z_START - CAMERA_Z_END) * progress
        points.rotation.y += 0.0008
        if (material) {
          material.opacity = Math.max(0.12, 0.6 * (1 - progress * 0.75))
        }

        renderer?.render(scene, camera)
      }
      tick()
    }

    init().catch(() => {
      // WebGL unavailable: the flat #030303 background remains.
    })

    return () => {
      cancelled = true
      if (frameId) cancelAnimationFrame(frameId)
      if (onResize) window.removeEventListener("resize", onResize)
      geometry?.dispose()
      material?.dispose()
      renderer?.dispose()
      renderer?.domElement.remove()
    }
  }, [])

  return (
    <div
      ref={mountRef}
      aria-hidden
      className="pointer-events-none fixed inset-0 z-[2] overflow-hidden [&>canvas]:block"
    />
  )
}
