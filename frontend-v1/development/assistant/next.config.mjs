/** Local chat UI check; production never imports this entry. */
export default {
  poweredByHeader: false,
  experimental: { cpus: 2, externalDir: true },
  async rewrites() { return [{ source: "/research/assistant/:path*", destination: "http://127.0.0.1:3111/research/assistant/:path*" }]; },
};
