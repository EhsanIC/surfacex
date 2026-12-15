import type { MetadataRoute } from "next";

// Public portfolio dashboard with sample data: allow crawlers.
export default function robots(): MetadataRoute.Robots {
  return {
    rules: {
      userAgent: "*",
      allow: "/",
    },
  };
}
