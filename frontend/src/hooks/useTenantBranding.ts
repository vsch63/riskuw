import { useEffect } from 'react'
import { useAuthStore } from '../context/authStore'
import { api } from '../api/client'

interface Branding {
  primary_color?: string
  secondary_color?: string
  logo_url?: string
  company_name?: string
  favicon_url?: string
  support_email?: string
}

function applyBranding(branding: Branding) {
  const root = document.documentElement
  if (branding.primary_color) root.style.setProperty('--brand-primary', branding.primary_color)
  if (branding.secondary_color) root.style.setProperty('--brand-secondary', branding.secondary_color)
  if (branding.logo_url) root.style.setProperty('--brand-logo', `url(${branding.logo_url})`)
  if (branding.company_name) root.style.setProperty('--brand-name', `"${branding.company_name}"`)
  if (branding.favicon_url) {
    const favicon = document.querySelector('link[rel="icon"]') as HTMLLinkElement
    if (favicon) favicon.href = branding.favicon_url
  }
}

export function useTenantBranding() {
  const { user } = useAuthStore()

  useEffect(() => {
    if (!user?.tenant_id) return

    api.get('/tenant/branding')
      .then(res => {
        if (res.data) {
          applyBranding(res.data)
        }
      })
      .catch(() => {
        // Silently fail - branding is optional
      })
  }, [user?.tenant_id])

  return null
}