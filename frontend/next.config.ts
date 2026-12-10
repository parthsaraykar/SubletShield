import type { NextConfig } from "next";

// Static export: the site is plain HTML/CSS/JS served from Cloudflare Pages (or any static host).
// All analysis happens in the FastAPI backend at NEXT_PUBLIC_API_BASE_URL.
const nextConfig: NextConfig = {
  output: "export",
  trailingSlash: true,
  images: { unoptimized: true },
  poweredByHeader: false,
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
};

export default nextConfig;
