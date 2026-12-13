import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // The FastAPI backend serves chart data as data URLs; no remote image domains needed.
  //
  // Single-container deployment: set NEXT_STATIC_EXPORT=1 to emit a fully static
  // site into web/out, which FastAPI serves (SERVE_WEB=1). Local `next build` and
  // Vercel deployments are unaffected.
  ...(process.env.NEXT_STATIC_EXPORT === "1"
    ? { output: "export" as const, trailingSlash: true }
    : {}),
};

export default nextConfig;
