import Link from "next/link";

import { Badge } from "@/components/atoms/badge";
import { Button } from "@/components/atoms/button";

// Public landing page (portfolio demo). Intentionally empty for now: a
// title, one line of context, and the way into the dashboard. Sample-data
// highlights can be added here later without touching the panel.
export default function Home() {
  return (
    <main className="flex min-h-svh flex-col items-center justify-center gap-6 p-6 text-center">
      <Badge variant="outline">Portfolio demo · sample data</Badge>
      <div className="flex flex-col items-center gap-3">
        <h1 className="font-heading text-4xl font-medium tracking-tight">
          SurfaceX
        </h1>
        <p className="max-w-md text-sm text-muted-foreground">
          A low-risk attack surface scanner for authorized security
          programs — subdomains, DNS, HTTP services, ports and change
          tracking, with sample data for you to explore.
        </p>
      </div>
      <div className="flex items-center gap-3">
        <Button size="lg" render={<Link href="/programs" />}>
          Open dashboard
        </Button>
        <Button size="lg" variant="outline" render={<Link href="/data" />}>
          Explore data
        </Button>
      </div>
    </main>
  );
}
