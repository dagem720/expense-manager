/** @type {import('next').NextConfig} */
const nextConfig = {
  // Bundles a production server into .next/standalone with only the files
  // it actually needs traced in — no node_modules copy required in the
  // runtime image. Cuts the production image from ~350MB down to tens of
  // MB, which matters directly for how fast a replica can cold-start when
  // scaling out under load (see frontend/Dockerfile.prod).
  output: "standalone",
  // Omits the `X-Powered-By: Next.js` response header — no functional
  // benefit, just doesn't advertise the framework/version to every client.
  poweredByHeader: false,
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
