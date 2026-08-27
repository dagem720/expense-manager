/** @type {import('next').NextConfig} */
const nextConfig = {
  // Django/DRF routes are trailing-slash-sensitive (e.g. /api/expenses/);
  // without this, Next's own trailing-slash normalization redirects those
  // requests before the rewrite below ever runs.
  skipTrailingSlashRedirect: true,
  async rewrites() {
    // Proxies browser calls to /api/* straight through to Django. This keeps
    // the auth cookies first-party (same origin as the page) so the browser
    // sends them automatically, with no CORS/third-party-cookie handling
    // needed on the client at all.
    const backendUrl = process.env.INTERNAL_API_BASE_URL || "http://localhost:8000/api";
    return [
      {
        source: "/api/:path*",
        destination: `${backendUrl}/:path*`,
      },
    ];
  },
};

module.exports = nextConfig;
