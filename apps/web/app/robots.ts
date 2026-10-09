import type { MetadataRoute } from "next";

/**
 * Person pages stay out of crawls in every mode (they also carry noindex, and
 * do not exist at all in company-only mode). There is no sitemap, and none may
 * list persons.
 */
export default function robots(): MetadataRoute.Robots {
  return {
    rules: {
      userAgent: "*",
      allow: "/",
      disallow: ["/person/", "/people", "/professional/", "/api/"],
    },
  };
}
