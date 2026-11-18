import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      '/api': {
        target: 'http://localhost:8000',
        changeOrigin: true,
        rewrite: (path) => path.replace(/^\/api/, ''),
      },
      // SSO flows hit /auth/sso/... directly (redirect_uri and the JSON
      // authorize endpoint are built by the backend on bare /auth paths).
      '/auth': {
        target: 'http://localhost:8000',
        changeOrigin: true,
      },
      // sysApi calls these paths directly (without /api prefix) — proxy them in dev
      '/system': {
        target: 'http://localhost:8000',
        changeOrigin: true,
      },
      '/tenants': {
        target: 'http://localhost:8000',
        changeOrigin: true,
      },
      '/underwriting': {
        target: 'http://localhost:8000',
        changeOrigin: true,
      },
      '/workbench': {
        target: 'http://localhost:8000',
        changeOrigin: true,
      },
      '/queue': {
        target: 'http://localhost:8000',
        changeOrigin: true,
      },
      '/batch': {
        target: 'http://localhost:8000',
        changeOrigin: true,
      },
      '/users': {
        target: 'http://localhost:8000',
        changeOrigin: true,
      },
      '/products': {
        target: 'http://localhost:8000',
        changeOrigin: true,
      },
      '/rules': {
        target: 'http://localhost:8000',
        changeOrigin: true,
      },
      '/formula': {
        target: 'http://localhost:8000',
        changeOrigin: true,
      },
      '/letter-templates': {
        target: 'http://localhost:8000',
        changeOrigin: true,
      },
      '/user-labels': {
        target: 'http://localhost:8000',
        changeOrigin: true,
      },
      '/analytics': {
        target: 'http://localhost:8000',
        changeOrigin: true,
      },
      '/uw-scales': {
        target: 'http://localhost:8000',
        changeOrigin: true,
      },
      '/aps': {
        target: 'http://localhost:8000',
        changeOrigin: true,
      },
      '/audit': {
        target: 'http://localhost:8000',
        changeOrigin: true,
      },
      '/reinsurance': {
        target: 'http://localhost:8000',
        changeOrigin: true,
      },
      '/notifications': {
        target: 'http://localhost:8000',
        changeOrigin: true,
      },
      '/sar-config': {
        target: 'http://localhost:8000',
        changeOrigin: true,
      },
      '/medical-standards': {
        target: 'http://localhost:8000',
        changeOrigin: true,
      },
      '/gst-config': {
        target: 'http://localhost:8000',
        changeOrigin: true,
      },
      '/gst-modal': {
        target: 'http://localhost:8000',
        changeOrigin: true,
      },
      '/modal-factor-config': {
        target: 'http://localhost:8000',
        changeOrigin: true,
      },
      '/output-interface': {
        target: 'http://localhost:8000',
        changeOrigin: true,
      },
      '/integrations': {
        target: 'http://localhost:8000',
        changeOrigin: true,
      },
      '/premium-formula': {
        target: 'http://localhost:8000',
        changeOrigin: true,
      },
      '/medical-documents': {
        target: 'http://localhost:8000',
        changeOrigin: true,
      },
      '/copilot': {
        target: 'http://localhost:8000',
        changeOrigin: true,
      },
    },
  },
})
