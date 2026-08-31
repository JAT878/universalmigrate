/** @type {import('next').NextConfig} */
const nextConfig = {
  output: "standalone",
  // In production, the API URL would come from an env var
  async rewrites() {
    return [
      {
        source: "/api/:path*",
        // API_INTERNAL_URL is the container-to-container address (e.g. http://api:8000).
      // Fall back to NEXT_PUBLIC_API_URL for plain local dev (no Docker).
      destination: `${process.env.API_INTERNAL_URL || process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000"}/api/:path*`,
      },
    ];
  },
};

module.exports = nextConfig;
