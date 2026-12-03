import type { NextConfig } from "next";
import { PHASE_DEVELOPMENT_SERVER } from "next/constants";

// The production build is a folder of static pages (out/) that app.py serves
// at / — no Node server at run time. `next dev` (port 3010) proxies /api/* to
// the Python server so the pages fetch the same relative /api/... in both.
const API = process.env.ATC_API ?? "http://127.0.0.1:8765";

export default function config(phase: string): NextConfig {
  const dev = phase === PHASE_DEVELOPMENT_SERVER;
  return {
    reactStrictMode: true,
    // every route is a folder with its own index.html: /plans/ -> out/plans/index.html
    trailingSlash: true,
    images: { unoptimized: true },
    devIndicators: false,
    ...(dev
      ? { async rewrites() { return [{ source: "/api/:path*", destination: `${API}/api/:path*` }]; } }
      : { output: "export" as const }),
  };
}
