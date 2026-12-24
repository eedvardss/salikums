import type { NextConfig } from "next";
const nextConfig: NextConfig = {
  devIndicators: false,
  // Searches travel in query strings; keep them out of the dev server's request log
  // (`next start` logs no requests).
  logging: { incomingRequests: { ignore: [/\?/] } },
  agentRules: false,
  // Load styles in import order (global sheets, then component modules), as development does.
  // The default reorders them per build, which silently changes widths and colours.
  experimental: { cssChunking: "strict" },
  turbopack: { root: process.cwd() },
  outputFileTracingRoot: process.cwd(),
  outputFileTracingIncludes: {
    "/map-worker/*": [
      "./node_modules/maplibre-gl/dist/maplibre-gl-worker.mjs",
      "./node_modules/maplibre-gl/dist/maplibre-gl-shared.mjs",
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
};
export default nextConfig;
