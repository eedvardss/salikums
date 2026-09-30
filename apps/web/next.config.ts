import type { NextConfig } from "next";
const nextConfig: NextConfig = {
  devIndicators: false,
  agentRules: false,
  turbopack: { root: process.cwd() },
  outputFileTracingRoot: process.cwd(),
  outputFileTracingIncludes: {
    "/fonts/ABCArealVariable.woff2": ["./assets/fonts/ABCArealVariable.woff2"],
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
