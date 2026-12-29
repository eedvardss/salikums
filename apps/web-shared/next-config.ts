import path from "node:path";
import type { NextConfig } from "next";

// Next.js runs in the app's own folder; packages and shared code sit above it.
const repository = path.resolve(process.cwd(), "../..");

/** The configuration of both websites; they differ only in the address of the other one. */
const siteConfig = (otherDesignUrl = ""): NextConfig => ({
  env: {
    OTHER_DESIGN_URL: otherDesignUrl,
    SITE_HAS_LOGIN: process.env.SITE_HAS_LOGIN ?? "",
  },
  devIndicators: false,
  // Searches travel in query strings; keep them out of the dev server's request log
  // (`next start` logs no requests).
  logging: { incomingRequests: { ignore: [/\?/] } },
  agentRules: false,
  experimental: {
    // Load styles in import order (global sheets, then component modules), as development does.
    // The default reorders them per build, which silently changes widths and colours.
    cssChunking: "strict",
    // apps/web-shared is compiled as part of each site.
    externalDir: true,
  },
  turbopack: { root: repository },
  outputFileTracingRoot: repository,
  outputFileTracingIncludes: {
    "/map-worker/*": [
      "../../node_modules/maplibre-gl/dist/maplibre-gl-worker.mjs",
      "../../node_modules/maplibre-gl/dist/maplibre-gl-shared.mjs",
    ],
  },
  async redirects() {
    return [
      {
        source: "/funding/:path*",
        destination: "/projects/:path*",
        permanent: false,
      },
      {
        source: "/opportunities",
        destination: "/projects/opportunities",
        permanent: false,
      },
    ];
  },
  async rewrites() {
    return [
      {
        source: "/api/v1/:path*",
        destination: `${process.env.API_URL || "http://127.0.0.1:8100"}/api/v1/:path*`,
      },
    ];
  },
});
export default siteConfig;
