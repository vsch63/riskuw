import { useEffect, useState } from 'react'
import { Tabs, Spin, Button, DatePicker, Space, message, Alert, Pagination, InputNumber } from 'antd'
import { PlusOutlined, EditOutlined, DeleteOutlined, EyeOutlined, CopyOutlined, DownloadOutlined, ReloadOutlined, KeyOutlined, UserOutlined, SafetyCertificateOutlined, SearchOutlined, CheckOutlined } from '@ant-design/icons'
import { api } from '../api/client'
import { useAuthStore } from '../context/authStore'
import { useTenantBranding } from '../hooks/useTenantBranding'
import { TenantBrandingForm } from '../components/TenantBrandingForm'
import { TenantUserTable } from '../components/TenantUserTable'
import { TenantApiKeyTable } from '../components/TenantApiKeyTable'
import { TenantAuditLogTable } from '../components/TenantAuditLogTable'

const { RangePicker } = DatePicker

interface TenantUser {
  id: string
  username: string
  email: string
  full_name?: string
  role: string
  is_active: boolean
  is_deleted: boolean
  invited_at?: string
  must_change_password: boolean
  last_login_at?: string
  tenant_id: string
}

interface ApiKey {
  id: string
  name: string
  key_prefix: string
  scopes: string[]
  expires_at?: string
  last_used_at?: string
  revoked_at?: string
  created_at: string
  created_by?: string
}

interface AuditEvent {
  event_id: number
  tenant_id: string
  user_id: string
  action: string
  resource: string
  resource_id?: string
  category: string
  outcome: string
  metadata?: Record<string, any>
  ip_address?: string
  user_agent?: string
  created_at: string
}

// Modal styles
const MODAL_STYLES = {
  content: { background: 'var(--navy-800)', border: '1px solid var(--alpha-09)' },
  header: { background: 'var(--navy-800)' },
  footer: { background: 'var(--navy-800)' },
}

// Role badge colors
const ROLE_BADGE: Record<string, React.CSSProperties> = {
  super_admin: { background: 'rgba(168,85,247,0.12)', color: '#a855f7', border: '1px solid rgba(168,85,247,0.2)' },
  admin: { background: 'rgba(168,85,247,0.08)', color: '#a855f7', border: '1px solid rgba(168,85,247,0.15)' },
  senior_underwriter: { background: 'rgba(251,191,36,0.1)', color: '#fbbf24', border: '1px solid rgba(251,191,36,0.2)' },
  underwriter: { background: 'rgba(0,212,170,0.1)', color: '#00d4aa', border: '1px solid rgba(0,212,170,0.2)' },
  agent: { background: 'rgba(96,165,250,0.1)', color: '#60a5fa', border: '1px solid rgba(96,165,250,0.2)' },
  readonly: { background: 'var(--alpha-05)', color: 'var(--slate-400)', border: '1px solid var(--alpha-12)' },
}

function RoleBadge({ role }: { role: string }) {
  const s = ROLE_BADGE[role] || ROLE_BADGE.readonly
  return (
    <span style={{
      ...s, display: 'inline-block',
      padding: '3px 9px', borderRadius: 5,
      fontSize: 11, fontWeight: 600,
      fontFamily: 'var(--font-mono, monospace)',
    }}>
      {role.replace(/_/g, ' ')}
    </span>
  )
}

function relTime(iso?: string): string {
  if (!iso) return '—'
  const diff = Math.floor((Date.now() - new Date(iso).getTime()) / 1000)
  if (diff < 60) return 'Just now'
  if (diff < 3600) return `${Math.floor(diff/60)}m ago`
  if (diff < 86400) return `${Math.floor(diff/3600)}h ago`
  if (diff < 7*86400) return `${Math.floor(diff/86400)}d ago`
  return new Date(iso).toLocaleDateString()
}

// ─── Main Page ─────────────────────────────────────────────────────────────────
export function TenantAdminPage() {
  const { user } = useAuthStore()

  // Initialize tenant branding on mount
  useTenantBranding()

  if (user?.role !== 'admin' && user?.role !== 'super_admin') {
    return (
      <div style={{ padding: '32px 36px', textAlign: 'center' }}>
        <Alert message="Access denied" description="Only tenant administrators can access this page." type="error" showIcon />
      </div>
    )
  }

  const tabs = [
    { key: 'branding', tab: 'Branding', children: <TenantBrandingForm /> },
    { key: 'users', tab: 'Users', children: <TenantUserTable /> },
    { key: 'api-keys', tab: 'API Keys', children: <TenantApiKeyTable /> },
    { key: 'audit-log', tab: 'Audit Log', children: <TenantAuditLogTable /> },
  ]

  return (
    <div style={{ padding: '32px 36px' }}>
      <div style={{ marginBottom: 24, display: 'flex', alignItems: 'flex-start', justifyContent: 'space-between' }}>
        <div>
          <h1 style={{ fontWeight: 700, fontSize: 20, color: 'var(--slate-200)', margin: 0, letterSpacing: '-0.02em', display: 'flex', alignItems: 'center', gap: 10 }}>
            <SafetyCertificateOutlined style={{ color: '#00d4aa' }} /> Tenant Administration
          </h1>
          <p style={{ color: '#6b7280', fontSize: 13, marginTop: 4, marginBottom: 0 }}>
            Manage branding, users, API keys, and audit logs for tenant <strong style={{ color: 'var(--slate-200)' }}>{user?.tenant_id}</strong>.
          </p>
        </div>
      </div>
      <Tabs
        defaultActiveKey="branding"
        items={tabs}
        tabBarStyle={{ borderBottom: '1px solid var(--alpha-07)', marginBottom: 24 }}
      />
    </div>
  )
}

export default TenantAdminPage