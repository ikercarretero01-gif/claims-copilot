import type { NextConfig } from "next";

// El panel llama a /api/... y Next.js lo reenvía a la API de FastAPI.
// Así el navegador solo habla con un origen (sin CORS) y la URL de la API
// se cambia por entorno sin tocar el código.
const API_URL = process.env.API_URL ?? "http://127.0.0.1:8000";

const nextConfig: NextConfig = {
  cacheComponents: true,
  partialPrefetching: true,
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
  async rewrites() {
    return [{ source: "/api/:path*", destination: `${API_URL}/api/:path*` }];
  },
};

export default nextConfig;
