import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

/** Independent Node host. The accepted static export remains unchanged. */
export default {
  poweredByHeader: false,
  output: "standalone",
  outputFileTracingRoot: resolve(dirname(fileURLToPath(import.meta.url)), ".."),
  // Next cuts a body that passes the middleware at 10 MB. A 10 MB file sent as base64 is larger; lib/proxy.ts sets the real limits.
  experimental: { cpus: 2, externalDir: true, middlewareClientMaxBodySize: 14 * 1024 * 1024 },
  async headers() {
    return [{ source: "/:path*", headers: [
      // Browsers use HTTPS only for this exact host (legacy. is separate, so no includeSubDomains).
      // Browsers remember it, so it starts at one day; raise it once live has run cleanly.
      { key: "Strict-Transport-Security", value: "max-age=86400" },
      { key: "X-Content-Type-Options", value: "nosniff" },
      { key: "Referrer-Policy", value: "same-origin" },
      { key: "X-Frame-Options", value: "DENY" },
      { key: "Permissions-Policy", value: "camera=(), microphone=(), geolocation=()" },
      { key: "Content-Security-Policy", value: "default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; connect-src 'self'; img-src 'self' data: https://cyberjapandata.gsi.go.jp; font-src 'self'; object-src 'none'; frame-src 'none'; form-action 'self' https://accounts.google.com; base-uri 'self'; frame-ancestors 'none'" },
    ] }];
  },
};
