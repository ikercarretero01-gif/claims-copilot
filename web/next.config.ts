import type { NextConfig } from "next";

// Dos modos:
// - Desarrollo/local: el panel llama a /api/... y Next.js lo reenvía a FastAPI
//   (API_URL), así el navegador solo habla con un origen.
// - STATIC_EXPORT=1 (despliegue): se exporta como web estática en `out/` y la
//   sirve la propia API de FastAPI, en el mismo origen; no hace falta proxy.
const API_URL = process.env.API_URL ?? "http://127.0.0.1:8000";
const STATIC_EXPORT = process.env.STATIC_EXPORT === "1";

const nextConfig: NextConfig = {
  // Cache Components no es compatible con la exportación estática; el panel
  // se renderiza entero en el navegador, así que no lo necesita en ese modo.
  ...(STATIC_EXPORT ? {} : { cacheComponents: true, partialPrefetching: true }),
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
  ...(STATIC_EXPORT
    ? { output: "export" as const }
    : {
        async rewrites() {
          return [{ source: "/api/:path*", destination: `${API_URL}/api/:path*` }];
        },
      }),
};

export default nextConfig;
