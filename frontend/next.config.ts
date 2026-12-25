import type { NextConfig } from "next";

// Where the API runs. The browser only ever talks to this site, which passes
// /api/v1 on, so the sign-in cookies belong to this site and work everywhere.
const api = (process.env.API_URL || "http://localhost:8000").trim().replace(/\/+$/, "").replace(/\/api\/v1$/, "");

const config: NextConfig = {
  poweredByHeader: false,
  // A free Render server needs up to a minute to wake up
  experimental: { proxyTimeout: 120_000 },
  async rewrites() {
    return [{ source: "/api/v1/:path*", destination: `${api}/api/v1/:path*` }];
  },
  async redirects() {
    return [
      { source: "/admin/challenges", destination: "/admin/events", permanent: false },
      { source: "/admin/events/create", destination: "/admin/events", permanent: false },
    ];
  },
  async headers() {
    return [{
      source: "/:path*",
      headers: [
        { key: "X-Content-Type-Options", value: "nosniff" },
        { key: "X-Frame-Options", value: "DENY" },
        { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
        { key: "Permissions-Policy", value: "camera=(), microphone=(), geolocation=()" },
        { key: "Content-Security-Policy", value: "frame-ancestors 'none'; base-uri 'self'; object-src 'none'; form-action 'self'" },
      ],
    }];
  },
};

export default config;
