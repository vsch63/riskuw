import { useEffect, useState } from 'react'
import { Table, Tag, Button, Space, Input, Select, Modal, Form, Popconfirm, Spin, message, Alert } from 'antd'
import { SearchOutlined, ReloadOutlined, PlusOutlined, DeleteOutlined } from '@ant-design/icons'
import { api } from '../api/client'

const { Option } = Select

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

const ROLES = ['admin', 'senior_underwriter', 'underwriter', 'agent', 'readonly']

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

const MODAL_STYLES = {
  content: { background: 'var(--navy-800)', border: '1px solid var(--alpha-09)' },
  header: { background: 'var(--navy-800)' },
  footer: { background: 'var(--navy-800)' },
}

export function TenantUserTable() {
  const [users, setUsers] = useState<TenantUser[]>([])
  const [loading, setLoading] = useState(true)
  const [search, setSearch] = useState('')
  const [roleFilter, setRoleFilter] = useState('ALL')
  const [statusFilter, setStatusFilter] = useState('ALL')
  const [inviteModalOpen, setInviteModalOpen] = useState(false)
  const [inviteLoading, setInviteLoading] = useState(false)
  const [inviteForm] = Form.useForm()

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