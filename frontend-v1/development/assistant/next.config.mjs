/** Local chat UI check; production never imports this entry. */
export default {
  poweredByHeader: false,
  experimental: { cpus: 2, externalDir: true },
  async rewrites() { return [{ source: "/research/assistant/:path*", destination: "http://127.0.0.1:3111/research/assistant/:path*" },
    { source: "/catalogue/sources/:path*", destination: "http://127.0.0.1:3111/catalogue/sources/:path*" },
    { source: "/catalogue/sources", destination: "http://127.0.0.1:3111/catalogue/sources" },
    { source: "/my-data/:path*", destination: "http://127.0.0.1:3111/my-data/:path*" },
    { source: "/catalogue/ctd/:path*", destination: "http://127.0.0.1:3111/catalogue/ctd/:path*" },
    { source: "/catalogue/edna/:path*", destination: "http://127.0.0.1:3111/catalogue/edna/:path*" }]; },
};
