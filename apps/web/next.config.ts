import type { NextConfig } from "next";
const nextConfig: NextConfig = {
  devIndicators: false,
  agentRules: false,
  turbopack: { root: process.cwd() },
  outputFileTracingRoot: process.cwd(),
  outputFileTracingIncludes: {
    "/map-worker/*": [
      "./node_modules/maplibre-gl/dist/maplibre-gl-worker.mjs",
      "./node_modules/maplibre-gl/dist/maplibre-gl-shared.mjs",
    ],
    "/fonts/ABCArealVariable.woff2": ["./assets/fonts/ABCArealVariable.woff2"],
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
