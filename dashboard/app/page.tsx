import type { Metadata } from "next"

import { LandingTemplate } from "@/components/templates/landing-template"

export const metadata: Metadata = {
  title: {
    absolute: "Trace0 / Cybersecurity Advisory",
  },
  description:
    "Vulnerability research, adversarial assessments, and strategic cyber risk advisory — for organizations that treat threats as existential.",
}

// Public landing page: components/templates/landing-template.tsx is a
// verbatim port of design/landing_pgae.html. The dashboard panel under
// /programs, /data, /queue and /jobs is unaffected.
export default function Home() {
  return <LandingTemplate />
}
