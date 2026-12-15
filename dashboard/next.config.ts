import type { NextConfig } from "next";

const apiUrl = (process.env.API_URL ?? "http://127.0.0.1:8000").replace(
  /\/+$/,
  ""
);

const isDev = process.env.NODE_ENV === "development";

// Static CSP (no nonce): the dashboard is a client-rendered app that only
// talks to its own origin (/api/backend rewrite), so same-origin script/
// style/connect with inline allowances for Next's runtime keeps it working
// while denying framing, plugins, base-uri hijack, and form exfiltration.
// 'unsafe-eval' and ws: are development-only (React dev overlays / HMR).
const contentSecurityPolicy = [
  "default-src 'self'",
  `script-src 'self' 'unsafe-inline'${isDev ? " 'unsafe-eval'" : ""}`,
  "style-src 'self' 'unsafe-inline'",
  "img-src 'self' data: blob:",
  "font-src 'self' data:",
  `connect-src 'self'${isDev ? " ws:" : ""}`,
  "object-src 'none'",
  "base-uri 'self'",
  "form-action 'self'",
  "frame-ancestors 'none'",
].join("; ");

// The landing page (/) is a verbatim port of design/landing_pgae.html,
// which loads GSAP, Lenis, Three.js, Iconify and Google Fonts from CDNs.
// It gets its own, route-scoped CSP allowing exactly those hosts; every
// other route keeps the strict same-origin policy above. 'unsafe-eval' is
// needed there for the dynamic import() of Three.js from esm.sh.
const landingContentSecurityPolicy = [
  "default-src 'self'",
  `script-src 'self' 'unsafe-inline' 'unsafe-eval' https://cdnjs.cloudflare.com https://unpkg.com https://code.iconify.design https://esm.sh`,
  "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com",
  "img-src 'self' data: blob: https://hoirqrkdgbmvpwutwuwj.supabase.co",
  "font-src 'self' data: https://fonts.gstatic.com",
  `connect-src 'self' https://esm.sh https://unpkg.com https://api.iconify.design${isDev ? " ws:" : ""}`,
  "object-src 'none'",
  "base-uri 'self'",
  "form-action 'self'",
  "frame-ancestors 'none'",
].join("; ");

const securityHeaders = [
  { key: "Content-Security-Policy", value: contentSecurityPolicy },
  { key: "X-Content-Type-Options", value: "nosniff" },
  { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
  { key: "X-Frame-Options", value: "DENY" },
  {
    key: "Strict-Transport-Security",
    value: "max-age=63072000; includeSubDomains",
  },
  {
    key: "Permissions-Policy",
    value: "camera=(), microphone=(), geolocation=()",
  },
];

const nextConfig: NextConfig = {
  poweredByHeader: false,
  async headers() {
    const landingSecurityHeaders = securityHeaders.map((header) =>
      header.key === "Content-Security-Policy"
        ? { ...header, value: landingContentSecurityPolicy }
        : header
    );
    return [
      {
        source: "/",
        headers: landingSecurityHeaders,
      },
      {
        // Everything except "/" (negative lookahead for the empty path).
        source: "/((?!$).*)",
        headers: securityHeaders,
      },
    ];
  },
  async rewrites() {
    return [
      {
        source: "/api/backend/:path*",
        destination: `${apiUrl}/:path*`,
      },
    ];
  },
  experimental: {
    agentFeedback: true,
    // The dashboard is a client-rendered panel, so pages are expected to
    // block. Only validate segments that opt in with `instant`.
    instantInsights: {
      validationLevel: "manual-warning",
    },
  },
  cacheComponents: true,
  partialPrefetching: true,
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
};

export default nextConfig;
