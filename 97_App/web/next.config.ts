import type { NextConfig } from "next";
import { PHASE_DEVELOPMENT_SERVER } from "next/constants";

// The production build is a folder of static pages (out/) that app.py serves
// at / — no Node server at run time. `next dev` (port 3010) proxies /api/* to
// the Python server so the pages fetch the same relative /api/... in both.
const API = process.env.ATC_API ?? "http://127.0.0.1:8765";
// D084 one link (Beda 03-12): the pages live under /planning (atc.bedaaps.tech/planning behind Production-Control's
// login, Traefik strips the prefix). The same build runs on the PC: app.py takes /planning/... and / alike.
export const BASE_PATH = process.env.NEXT_PUBLIC_BASE_PATH ?? "/planning";

export default function config(phase: string): NextConfig {
  const dev = phase === PHASE_DEVELOPMENT_SERVER;
  return {
    reactStrictMode: true,
    turbopack: { root: __dirname },
    basePath: BASE_PATH || undefined,
    env: { NEXT_PUBLIC_BASE_PATH: BASE_PATH },
    // every route is a folder with its own index.html: /plans/ -> out/plans/index.html
    trailingSlash: true,
    images: { unoptimized: true },
    devIndicators: false,
    ...(dev
      ? { async rewrites() { return [{ source: "/api/:path*", destination: `${API}/api/:path*`, basePath: false as const }]; } }
      : { output: "export" as const }),
  };
}
