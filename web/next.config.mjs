// Build a standalone server and forward browser API routes to the internal FastAPI service.
export default {
  devIndicators: false,
  output: "standalone",
  experimental: { cpus: 2 },
  async rewrites() {
    return [
      {
        source: "/api/:path*",
        destination:
          (process.env.API_INTERNAL_URL || "http://127.0.0.1:8100") +
          "/api/:path*",
      },
    ];
  },
};
