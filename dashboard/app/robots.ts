import type { MetadataRoute } from "next";

// Private, login-gated operator tool: disallow all crawlers entirely
// (metadata robots tags say the same; this covers the login page itself).
export default function robots(): MetadataRoute.Robots {
  return {
    rules: {
      userAgent: "*",
      disallow: "/",
    },
  };
}
