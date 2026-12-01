import type { NextConfig } from 'next'

const API_URL = process.env.API_URL ?? 'http://api:8000'

const nextConfig: NextConfig = {
  output: 'standalone',
  async rewrites() {
    return [
      {
        // Proxy /api/* → backend, but skip /api/auth/* and /api/boards/*/subscribe
        // (subscribe is handled by its own route handler for proper SSE streaming)
        source: '/api/:path((?!auth|boards/\\d+/subscribe).*)',
        destination: `${API_URL}/:path*`,
      },
    ]
  },
}

export default nextConfig
