import type { NextConfig } from 'next'

const API_URL = process.env.API_URL ?? 'http://api:8000'

const nextConfig: NextConfig = {
  output: 'standalone',
  async rewrites() {
    return [
      {
        // Proxy /api/* → backend, but skip /api/auth/* (handled by Better Auth)
        source: '/api/:path((?!auth).*)',
        destination: `${API_URL}/:path*`,
      },
    ]
  },
}

export default nextConfig
