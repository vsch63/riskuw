import { useEffect, useState } from 'react'
import { Tabs, Spin, Button, Modal, Form, Input, Select, Table, Tag, Popconfirm, DatePicker, Space, Upload, message, ColorPicker, Alert, Pagination, InputNumber } from 'antd'
import { PlusOutlined, EditOutlined, DeleteOutlined, EyeOutlined, CopyOutlined, DownloadOutlined, ReloadOutlined, KeyOutlined, UserOutlined, SafetyCertificateOutlined, SearchOutlined, CheckOutlined } from '@ant-design/icons'
import { api } from '../api/client'
import { useAuthStore } from '../context/authStore'
import { useTenantBranding } from '../hooks/useTenantBranding'

const { Option } = Select
const { RangePicker } = DatePicker
const { TextArea } = Input

// Types
interface Branding {
  primary_color?: string
  secondary_color?: string
  logo_url?: string
  company_name?: string
  favicon_url?: string
  support_email?: string
  updated_at?: string
  updated_by?: string
}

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

// ─── Branding Tab ──────────────────────────────────────────────────────────────
function BrandingTab() {
  const [form] = Form.useForm()
  const [branding, setBranding] = useState<Branding>({})
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [previewUrl, setPreviewUrl] = useState<string>('')

  const load = async () => {
    setLoading(true)
    try {
      const r = await api.get('/tenant/branding')
      if (r.data) {
        setBranding(r.data)
        form.setFieldsValue(r.data)
      }
    } catch {
      message.error('Failed to load branding')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => { load() }, [])

  const onFinish = async (values: Branding) => {
    setSaving(true)
    try {
      await api.put('/tenant/branding', values)
      message.success('Branding saved')
      load()
    } catch (e: any) {
      message.error(e?.response?.data?.detail || 'Failed to save')
    } finally {
      setSaving(false)
    }
  }

  const handleLogoChange = async (info: any) => {
    if (info.file.status === 'done') {
      // In production, upload to S3/blob storage and get URL
      // For now, use object URL for preview
      const url = URL.createObjectURL(info.file.originFileObj!)
      setPreviewUrl(url)
      form.setFieldValue('logo_url', url)
    }
  }

  if (loading) return <Spin size="large" style={{ display: 'block', margin: '60px auto' }} />

  return (
    <div style={{ maxWidth: 900 }}>
      <Alert
        message="Customize your tenant's visual identity. Changes apply globally to all users in this tenant."
        type="info" showIcon
        style={{ marginBottom: 24, background: 'rgba(0,212,170,0.05)', border: '1px solid rgba(0,212,170,0.18)' }}
      />

      <Form form={form} layout="vertical" onFinish={onFinish} requiredMark={false}>
        <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 24, marginBottom: 24 }}>
          {/* Colors */}
          <div style={{ background: 'var(--alpha-02)', border: '1px solid var(--alpha-07)', borderRadius: 12, padding: '20px 24px' }}>
            <div style={{ fontSize: 11, fontWeight: 600, color: '#6b7280', textTransform: 'uppercase', letterSpacing: '0.08em', marginBottom: 16 }}>
              Colors
            </div>
            <Form.Item name="primary_color" label="Primary Color" help="Main brand color (buttons, links, accents)">
              <ColorPicker
                format="hex"
                style={{ width: '100%' }}
                value={branding.primary_color || '#00d4aa'}
                onChange={color => form.setFieldValue('primary_color', color?.hex || '#00d4aa')}
              />
            </Form.Item>
            <Form.Item name="secondary_color" label="Secondary Color" help="Supporting brand color">
              <ColorPicker
                format="hex"
                style={{ width: '100%' }}
                value={branding.secondary_color || '#0f172a'}
                onChange={color => form.setFieldValue('secondary_color', color?.hex || '#0f172a')}
              />
            </Form.Item>
          </div>

          {/* Company & Logo */}
          <div style={{ background: 'var(--alpha-02)', border: '1px solid var(--alpha-07)', borderRadius: 12, padding: '20px 24px' }}>
            <div style={{ fontSize: 11, fontWeight: 600, color: '#6b7280', textTransform: 'uppercase', letterSpacing: '0.08em', marginBottom: 16 }}>
              Identity
            </div>
            <Form.Item name="company_name" label="Company Name" help="Displayed in header, emails, and documents">
              <Input placeholder="Acme Insurance Ltd" />
            </Form.Item>
            <Form.Item name="support_email" label="Support Email" help="Contact email shown in help footers">
              <Input placeholder="support@acme.com" />
            </Form.Item>
            <Form.Item name="logo_url" label="Logo" help="PNG/SVG, max 200px width. Recommended: transparent background">
              <Upload
                accept="image/png,image/svg+xml,image/jpeg"
                listType="picture-card"
                onChange={handleLogoChange}
                showUploadList={false}
              >
                {previewUrl || branding.logo_url ? (
                  <img src={previewUrl || branding.logo_url} alt="Logo preview" style={{ width: 120, height: 80, objectFit: 'contain' }} />
                ) : (
                  <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center', height: 80 }}>
                    <PlusOutlined style={{ fontSize: 24, color: 'var(--slate-500)' }} />
                    <span style={{ fontSize: 12, color: 'var(--slate-500)', marginTop: 8 }}>Upload Logo</span>
                  </div>
                )}
              </Upload>
            </Form.Item>
            <Form.Item name="favicon_url" label="Favicon URL" help="Optional .ico or .png URL (32x32)">
              <Input placeholder="https://cdn.example.com/favicon.ico" />
            </Form.Item>
          </div>
        </div>

        {/* Live Preview */}
        <div style={{ background: 'var(--alpha-02)', border: '1px solid var(--alpha-07)', borderRadius: 12, padding: '20px 24px', marginBottom: 24 }}>
          <div style={{ fontSize: 11, fontWeight: 600, color: '#6b7280', textTransform: 'uppercase', letterSpacing: '0.08em', marginBottom: 16 }}>
            Live Preview
          </div>
          <div style={{
            padding: '24px', borderRadius: 8,
            background: 'var(--navy-800)', border: '1px solid var(--alpha-06)',
            display: 'flex', alignItems: 'center', gap: 16
          }}>
            {(previewUrl || branding.logo_url) && (
              <img src={previewUrl || branding.logo_url} alt="Logo" style={{ height: 40, maxWidth: 160 }} />
            )}
            <div style={{ flex: 1 }}>
              <div style={{ fontSize: 18, fontWeight: 700, color: branding.primary_color || '#00d4aa' }}>
                {branding.company_name || 'Your Company Name'}
              </div>
              <div style={{ fontSize: 12, color: 'var(--slate-400)', marginTop: 4 }}>
                Primary: {branding.primary_color || '#00d4aa'} • Secondary: {branding.secondary_color || '#0f172a'}
              </div>
            </div>
            <Button type="primary" style={{ background: branding.primary_color || '#00d4aa', borderColor: branding.primary_color || '#00d4aa', color: '#060d1f' }}>
              Primary Button
            </Button>
          </div>
        </div>

        <Button type="primary" htmlType="submit" loading={saving} icon={<CheckOutlined />} size="large">
          Save Branding
        </Button>
      </Form>
    </div>
  )
}

// ─── Users Tab ─────────────────────────────────────────────────────────────────
function UsersTab() {
  const [users, setUsers] = useState<TenantUser[]>([])
  const [loading, setLoading] = useState(true)
  const [search, setSearch] = useState('')
  const [roleFilter, setRoleFilter] = useState('ALL')
  const [statusFilter, setStatusFilter] = useState('ALL')
  const [inviteModalOpen, setInviteModalOpen] = useState(false)
  const [inviteLoading, setInviteLoading] = useState(false)
  const [inviteForm] = Form.useForm()

  const ROLES = ['admin', 'senior_underwriter', 'underwriter', 'agent', 'readonly']

  const load = async () => {
    setLoading(true)
    try {
      const r = await api.get('/tenant/users')
      setUsers(Array.isArray(r.data) ? r.data : [])
    } catch {
      message.error('Failed to load users')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => { load() }, [])

  const inviteUser = async (values: any) => {
    setInviteLoading(true)
    try {
      await api.post('/tenant/users/invite', values)
      message.success(`Invitation sent to ${values.email}`)
      setInviteModalOpen(false)
      inviteForm.resetFields()
      load()
    } catch (e: any) {
      message.error(e?.response?.data?.detail || 'Failed to invite user')
    } finally {
      setInviteLoading(false)
    }
  }

  const updateRole = async (userId: string, newRole: string) => {
    try {
      await api.put(`/tenant/users/${userId}/role`, { role: newRole })
      message.success('Role updated')
      load()
    } catch (e: any) {
      message.error(e?.response?.data?.detail || 'Failed to update role')
    }
  }

  const softDelete = async (userId: string) => {
    try {
      await api.delete(`/tenant/users/${userId}`)
      message.success('User removed')
      load()
    } catch (e: any) {
      message.error(e?.response?.data?.detail || 'Failed to remove user')
    }
  }

  const filtered = users.filter(u => {
    const q = search.toLowerCase()
    const sOk = !q || u.username.includes(q) || u.email.includes(q) || (u.full_name || '').toLowerCase().includes(q)
    const rOk = roleFilter === 'ALL' || u.role === roleFilter
    const stOk = statusFilter === 'ALL' || (statusFilter === 'ACTIVE' && u.is_active && !u.is_deleted) || (statusFilter === 'INACTIVE' && (!u.is_active || u.is_deleted))
    return sOk && rOk && stOk
  })

  const cols = [
    {
      title: 'User', dataIndex: 'username', width: 220,
      render: (v: string, u: TenantUser) => (
        <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
          <div style={{
            width: 32, height: 32, borderRadius: '50%',
            background: ROLE_BADGE[u.role]?.background || ROLE_BADGE.readonly.background,
            color: ROLE_BADGE[u.role]?.color || ROLE_BADGE.readonly.color,
            display: 'flex', alignItems: 'center', justifyContent: 'center',
            fontSize: 11, fontWeight: 700, letterSpacing: '0.03em', flexShrink: 0,
          }}>
            {v.slice(0, 2).toUpperCase()}
          </div>
          <div>
            <div style={{ fontFamily: 'var(--font-mono, monospace)', fontSize: 13, color: 'var(--slate-200)', fontWeight: 600 }}>{v}</div>
            <div style={{ fontSize: 11, color: '#6b7280', marginTop: 1 }}>{u.full_name || u.email}</div>
            {u.invited_at && !u.last_login_at && (
              <Tag color="gold" style={{ marginTop: 4, fontSize: 10 }}>Pending Invite</Tag>
            )}
          </div>
        </div>
      ),
    },
    { title: 'Email', dataIndex: 'email', width: 200 },
    {
      title: 'Role', dataIndex: 'role', width: 160,
      render: (v: string) => <RoleBadge role={v} />,
    },
    {
      title: 'Status', dataIndex: 'is_active', width: 120,
      render: (v: boolean, u: TenantUser) => (
        <span style={{ display: 'inline-flex', alignItems: 'center', gap: 6, fontSize: 12 }}>
          <span style={{ width: 7, height: 7, borderRadius: '50%', background: (v && !u.is_deleted) ? '#22c55e' : '#ef4444', display: 'inline-block' }} />
          <span style={{ color: (v && !u.is_deleted) ? '#86efac' : '#fca5a5' }}>
            {u.is_deleted ? 'Deleted' : (v ? 'Active' : 'Inactive')}
          </span>
        </span>
      ),
    },
    {
      title: 'Last Login', dataIndex: 'last_login_at', width: 140,
      render: (v: string) => <span style={{ fontSize: 12, color: '#6b7280' }}>{relTime(v)}</span>,
    },
    {
      title: 'Actions', width: 180,
      render: (_: any, u: TenantUser) => (
        <Space>
          <Select
            value={u.role}
            options={ROLES.map(r => ({ value: r, label: r.replace(/_/g, ' ') }))}
            onChange={v => updateRole(u.id, v)}
            style={{ width: 140 }}
            disabled={u.is_deleted}
          />
          {u.is_deleted ? null : (
            <Popconfirm
              title="Remove user?"
              description="This will soft-delete the user. They can be restored by an admin."
              onConfirm={() => softDelete(u.id)}
              okText="Yes" cancelText="No"
            >
              <Button size="small" danger icon={<DeleteOutlined />}>Remove</Button>
            </Popconfirm>
          )}
        </Space>
      ),
    },
  ]

  return (
    <div>
      <div style={{ display: 'flex', gap: 10, marginBottom: 16, alignItems: 'center' }}>
        <Input
          prefix={<SearchOutlined style={{ color: '#6b7280' }} />}
          placeholder="Search by username, name or email…"
          value={search} onChange={e => setSearch(e.target.value)}
          style={{ maxWidth: 300 }} allowClear
        />
        <Select value={roleFilter} onChange={setRoleFilter} style={{ width: 180 }}>
          <Option value="ALL">All roles</Option>
          {ROLES.map(r => <Option key={r} value={r}>{r.replace(/_/g, ' ')}</Option>)}
        </Select>
        <Select value={statusFilter} onChange={setStatusFilter} style={{ width: 140 }}>
          <Option value="ALL">All statuses</Option>
          <Option value="ACTIVE">Active</Option>
          <Option value="INACTIVE">Inactive/Deleted</Option>
        </Select>
        <Button icon={<ReloadOutlined />} onClick={load} loading={loading} style={{ marginLeft: 'auto' }}>
          Refresh
        </Button>
        <Button type="primary" icon={<PlusOutlined />} onClick={() => { inviteForm.resetFields(); setInviteModalOpen(true) }}>
          Invite User
        </Button>
      </div>

      {loading
        ? <div style={{ display: 'flex', justifyContent: 'center', padding: '60px 0' }}><Spin size="large" /></div>
        : (
          <Table
            dataSource={filtered} columns={cols} rowKey="id"
            size="middle" pagination={{ pageSize: 15, showSizeChanger: false }}
            locale={{ emptyText: 'No users match your filters' }}
          />
        )
      }

      {/* Invite Modal */}
      <Modal
        title={<span style={{ color: 'var(--slate-200)' }}>Invite New User</span>}
        open={inviteModalOpen} onCancel={() => setInviteModalOpen(false)} onOk={() => inviteForm.validateFields().then(inviteUser)}
        confirmLoading={inviteLoading} okText="Send Invite" styles={MODAL_STYLES} width={520}>
        <Form form={inviteForm} layout="vertical" style={{ marginTop: 16 }}>
          <Form.Item name="email" label="Email" rules={[{ required: true, type: 'email', message: 'Valid email required' }]}>
            <Input placeholder="newuser@company.com" />
          </Form.Item>
          <Form.Item name="role" label="Role" initialValue="underwriter" rules={[{ required: true }]}>
            <Select placeholder="Select role…">
              {ROLES.map(r => <Option key={r} value={r}>{r.replace(/_/g, ' ')}</Option>)}
            </Select>
          </Form.Item>
          <Alert
            message="An invitation email will be sent with a secure link. The invited user must set their password on first login."
            type="info" showIcon style={{ marginTop: 16 }}
          />
        </Form>
      </Modal>
    </div>
  )
}

// ─── API Keys Tab ──────────────────────────────────────────────────────────────
function ApiKeysTab() {
  const [keys, setKeys] = useState<ApiKey[]>([])
  const [loading, setLoading] = useState(true)
  const [createModalOpen, setCreateModalOpen] = useState(false)
  const [createLoading, setCreateLoading] = useState(false)
  const [newKeySecret, setNewKeySecret] = useState<string>('')
  const [createForm] = Form.useForm()

  const SCOPES = [
    'products:read', 'products:write',
    'evaluations:read', 'evaluations:write',
    'cases:read', 'cases:write',
  ]

  const load = async () => {
    setLoading(true)
    try {
      const r = await api.get('/tenant/api-keys')
      setKeys(Array.isArray(r.data) ? r.data : [])
    } catch {
      message.error('Failed to load API keys')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => { load() }, [])

  const createKey = async (values: any) => {
    setCreateLoading(true)
    try {
      const r = await api.post('/tenant/api-keys', values)
      setNewKeySecret(r.data.api_key) // Only shown once!
      message.success('API key created — copy the secret now!')
      setCreateModalOpen(false)
      createForm.resetFields()
      load()
    } catch (e: any) {
      message.error(e?.response?.data?.detail || 'Failed to create key')
    } finally {
      setCreateLoading(false)
    }
  }

  const revokeKey = async (keyId: string) => {
    try {
      await api.delete(`/tenant/api-keys/${keyId}`)
      message.success('API key revoked')
      load()
    } catch (e: any) {
      message.error(e?.response?.data?.detail || 'Failed to revoke')
    }
  }

  const copySecret = () => {
    navigator.clipboard.writeText(newKeySecret)
    message.success('Copied to clipboard!')
  }

  const cols = [
    { title: 'Name', dataIndex: 'name', width: 180 },
    {
      title: 'Prefix', dataIndex: 'key_prefix', width: 140,
      render: (v: string) => <span style={{ fontFamily: 'var(--font-mono, monospace)', fontSize: 12, color: 'var(--slate-400)' }}>{v}••••••</span>,
    },
    {
      title: 'Scopes', dataIndex: 'scopes', width: 240,
      render: (v: string[]) => (
        <Space wrap>
          {v.map(s => <Tag key={s} color="blue" style={{ fontSize: 10 }}>{s}</Tag>)}
        </Space>
      ),
    },
    {
      title: 'Status', dataIndex: 'revoked_at', width: 120,
      render: (v: string) => v
        ? <Tag color="red">Revoked</Tag>
        : <Tag color="green">Active</Tag>,
    },
    { title: 'Created', dataIndex: 'created_at', width: 140, render: (v: string) => <span style={{ fontSize: 12, color: '#6b7280' }}>{relTime(v)}</span> },
    { title: 'Last Used', dataIndex: 'last_used_at', width: 140, render: (v: string) => <span style={{ fontSize: 12, color: '#6b7280' }}>{relTime(v) || '—'}</span> },
    {
      title: 'Actions', width: 100,
      render: (_: any, k: ApiKey) => k.revoked_at ? null : (
        <Popconfirm title="Revoke this API key?" onConfirm={() => revokeKey(k.id)} okText="Yes" cancelText="No">
          <Button size="small" danger icon={<DeleteOutlined />}>Revoke</Button>
        </Popconfirm>
      ),
    },
  ]

  return (
    <div>
      <div style={{ display: 'flex', gap: 10, marginBottom: 16, alignItems: 'center' }}>
        <Button icon={<ReloadOutlined />} onClick={load} loading={loading} style={{ marginRight: 'auto' }}>
          Refresh
        </Button>
        <Button type="primary" icon={<KeyOutlined />} onClick={() => { createForm.resetFields(); setNewKeySecret(''); setCreateModalOpen(true) }}>
          Create API Key
        </Button>
      </div>

      {loading
        ? <div style={{ display: 'flex', justifyContent: 'center', padding: '60px 0' }}><Spin size="large" /></div>
        : (
          <Table
            dataSource={keys} columns={cols} rowKey="id"
            size="middle" pagination={{ pageSize: 15, showSizeChanger: false }}
            locale={{ emptyText: 'No API keys created yet' }}
          />
        )
      }

      {/* Create Modal */}
      <Modal
        title={<span style={{ color: 'var(--slate-200)' }}>Create API Key</span>}
        open={createModalOpen} onCancel={() => setCreateModalOpen(false)} onOk={() => createForm.validateFields().then(createKey)}
        confirmLoading={createLoading} okText="Create Key" styles={MODAL_STYLES} width={520}>
        <Form form={createForm} layout="vertical" style={{ marginTop: 16 }}>
          <Form.Item name="name" label="Key Name" rules={[{ required: true, message: 'Required' }]}>
            <Input placeholder="e.g. Production API Key" />
          </Form.Item>
          <Form.Item name="scopes" label="Scopes" rules={[{ required: true, message: 'Select at least one scope' }]}>
            <Select mode="multiple" placeholder="Select scopes…" style={{ width: '100%' }}>
              {SCOPES.map(s => <Option key={s} value={s}>{s}</Option>)}
            </Select>
          </Form.Item>
          <Form.Item name="expires_in_days" label="Expires In (days)" help="Leave blank for no expiry">
            <InputNumber min={1} max={3650} style={{ width: '100%' }} placeholder="e.g. 90" />
          </Form.Item>
          <Alert
            message="The API key secret will be shown ONLY ONCE after creation. Copy and store it securely — it cannot be retrieved again."
            type="warning" showIcon style={{ marginTop: 16 }}
          />
        </Form>
      </Modal>

      {/* Secret Display Modal */}
      {newKeySecret && (
        <Modal
          title={<span style={{ color: 'var(--slate-200)', display: 'flex', alignItems: 'center', gap: 8 }}><KeyOutlined style={{ color: '#fbbf24' }} />API Key Created — Copy Now</span>}
          open={true} onCancel={() => setNewKeySecret('')} footer={null}
          styles={MODAL_STYLES} width={520} destroyOnClose>
          <div style={{ padding: '8px 0' }}>
            <div style={{ fontSize: 13, color: 'var(--slate-400)', marginBottom: 16 }}>
              This secret will never be shown again. Store it securely.
            </div>
            <div style={{
              display: 'flex', gap: 8, marginBottom: 16,
              background: 'var(--navy-800)', border: '1px solid var(--alpha-07)', borderRadius: 8, padding: '12px 16px'
            }}>
              <span style={{ flex: 1, fontFamily: 'var(--font-mono, monospace)', fontSize: 13, color: '#00d4aa', wordBreak: 'break-all' }}>
                {newKeySecret}
              </span>
              <Button icon={<CopyOutlined />} onClick={copySecret} type="primary">Copy</Button>
            </div>
            <div style={{ fontSize: 12, color: '#f87171' }}>
              ⚠ This is the only time the full key is displayed.
            </div>
          </div>
        </Modal>
      )}
    </div>
  )
}

// ─── Audit Log Tab ─────────────────────────────────────────────────────────────
function AuditLogTab() {
  const [events, setEvents] = useState<AuditEvent[]>([])
  const [loading, setLoading] = useState(true)
  const [pagination, setPagination] = useState({ page: 1, pageSize: 50, total: 0 })
  const [filters, setFilters] = useState({
    dateFrom: null as any,
    dateTo: null as any,
    category: '',
    outcome: '',
    search: '',
  })

  const CATEGORIES = ['authentication', 'authorization', 'data_access', 'data_modification', 'configuration', 'api', 'system']
  const OUTCOMES = ['success', 'failure', 'error']

  const load = async () => {
    setLoading(true)
    try {
      const params: Record<string, any> = {
        page: pagination.page,
        page_size: pagination.pageSize,
      }
      if (filters.dateFrom) params.date_from = filters.dateFrom.format('YYYY-MM-DD')
      if (filters.dateTo) params.date_to = filters.dateTo.format('YYYY-MM-DD')
      if (filters.category) params.category = filters.category
      if (filters.outcome) params.outcome = filters.outcome
      if (filters.search) params.search = filters.search

      const r = await api.get('/tenant/audit-log', { params })
      setEvents(r.data.events || [])
      setPagination(prev => ({ ...prev, total: r.data.total || 0 }))
    } catch {
      message.error('Failed to load audit log')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => { load() }, [pagination.page])

  const handleTableChange = (p: any) => {
    setPagination(prev => ({ ...prev, page: p.current, pageSize: p.pageSize }))
  }

  const handleSearch = (values: any) => {
    setFilters(prev => ({ ...prev, ...values }))
    setPagination(prev => ({ ...prev, page: 1 }))
  }

  const resetFilters = () => {
    setFilters({ dateFrom: null, dateTo: null, category: '', outcome: '', search: '' })
    setPagination(prev => ({ ...prev, page: 1 }))
  }

  const exportCSV = () => {
    const headers = ['Event ID', 'Timestamp', 'User', 'Action', 'Resource', 'Resource ID', 'Category', 'Outcome', 'IP Address']
    const rows = events.map(e => [
      e.event_id,
      e.created_at,
      e.user_id,
      e.action,
      e.resource,
      e.resource_id || '',
      e.category,
      e.outcome,
      e.ip_address || '',
    ])
    const csv = [headers, ...rows].map(r => r.map(v => `"${String(v).replace(/"/g, '""')}"`).join(',')).join('\n')
    const blob = new Blob([csv], { type: 'text/csv' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `audit-log-${new Date().toISOString().split('T')[0]}.csv`
    a.click()
    URL.revokeObjectURL(url)
  }

  const cols = [
    { title: 'Event ID', dataIndex: 'event_id', width: 90 },
    { title: 'Timestamp', dataIndex: 'created_at', width: 160, render: (v: string) => relTime(v) },
    { title: 'User', dataIndex: 'user_id', width: 140 },
    { title: 'Action', dataIndex: 'action', width: 140 },
    { title: 'Resource', dataIndex: 'resource', width: 140 },
    { title: 'Resource ID', dataIndex: 'resource_id', width: 140, render: (v: string) => v ? <span style={{ fontFamily: 'monospace', fontSize: 11 }}>{v}</span> : '—' },
    { title: 'Category', dataIndex: 'category', width: 140 },
    {
      title: 'Outcome', dataIndex: 'outcome', width: 100,
      render: (v: string) => <Tag color={v === 'success' ? 'green' : v === 'failure' ? 'red' : 'orange'}>{v}</Tag>,
    },
    { title: 'IP Address', dataIndex: 'ip_address', width: 140, render: (v: string) => v || '—' },
  ]

  return (
    <div>
      {/* Filters */}
      <div style={{ background: 'var(--alpha-02)', border: '1px solid var(--alpha-07)', borderRadius: 12, padding: '16px 20px', marginBottom: 16 }}>
        <Form layout="inline" onFinish={handleSearch} initialValues={filters} style={{ display: 'flex', gap: 12, flexWrap: 'wrap', alignItems: 'flex-end' }}>
          <Form.Item name="dateFrom" label="From" noStyle>
            <RangePicker
              style={{ width: 260 }}
              onChange={(dates) => {
                if (dates) form.setFieldsValue({ dateFrom: dates[0], dateTo: dates[1] })
              }}
            />
          </Form.Item>
          <Form.Item name="category" label="Category" noStyle>
            <Select placeholder="Category" style={{ width: 160 }} options={CATEGORIES.map(c => ({ value: c, label: c }))} />
          </Form.Item>
          <Form.Item name="outcome" label="Outcome" noStyle>
            <Select placeholder="Outcome" style={{ width: 140 }} options={OUTCOMES.map(o => ({ value: o, label: o }))} />
          </Form.Item>
          <Form.Item name="search" label="Search" noStyle>
            <Input placeholder="Search action, resource…" style={{ width: 220 }} prefix={<SearchOutlined />} allowClear />
          </Form.Item>
          <Form.Item noStyle>
            <Button type="primary" htmlType="submit" icon={<SearchOutlined />}>Filter</Button>
          </Form.Item>
          <Form.Item noStyle>
            <Button onClick={resetFilters} icon={<ReloadOutlined />}>Reset</Button>
          </Form.Item>
          <Button icon={<DownloadOutlined />} onClick={exportCSV} style={{ marginLeft: 'auto' }}>
            Export CSV
          </Button>
        </Form>
      </div>

      {loading
        ? <div style={{ display: 'flex', justifyContent: 'center', padding: '60px 0' }}><Spin size="large" /></div>
        : (
          <>
            <Table
              dataSource={events} columns={cols} rowKey="event_id"
              size="middle" pagination={false}
              locale={{ emptyText: 'No audit events match your filters' }}
            />
            <div style={{ display: 'flex', justifyContent: 'center', marginTop: 16 }}>
              <Pagination
                current={pagination.page}
                pageSize={pagination.pageSize}
                total={pagination.total}
                onChange={page => setPagination(prev => ({ ...prev, page }))}
                onShowSizeChange={(_, pageSize) => setPagination(prev => ({ ...prev, pageSize, page: 1 }))}
                showSizeChanger
                showTotal={(total, range) => `${range[0]}-${range[1]} of ${total}`}
                itemRender={(page, type, original) => {
                  if (type === 'page' || type === 'prev' || type === 'next') return original
                  return null
                }}
              />
            </div>
          </>
        )
      }
    </div>
  )
}

// Need to import Pagination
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
    { key: 'branding', tab: 'Branding', children: <BrandingTab /> },
    { key: 'users', tab: 'Users', children: <UsersTab /> },
    { key: 'api-keys', tab: 'API Keys', children: <ApiKeysTab /> },
    { key: 'audit-log', tab: 'Audit Log', children: <AuditLogTab /> },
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