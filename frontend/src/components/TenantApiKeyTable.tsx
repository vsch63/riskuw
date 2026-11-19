import { useEffect, useState } from 'react'
import { Table, Tag, Button, Space, Select, Modal, Form, Popconfirm, Spin, message, InputNumber, Alert, Input } from 'antd'
import { KeyOutlined, DeleteOutlined, CopyOutlined, ReloadOutlined, SearchOutlined } from '@ant-design/icons'
import { api } from '../api/client'

const { Option } = Select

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

const SCOPES = [
  'products:read', 'products:write',
  'evaluations:read', 'evaluations:write',
  'cases:read', 'cases:write',
]

const MODAL_STYLES = {
  content: { background: 'var(--navy-800)', border: '1px solid var(--alpha-09)' },
  header: { background: 'var(--navy-800)' },
  footer: { background: 'var(--navy-800)' },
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

export function TenantApiKeyTable() {
  const [keys, setKeys] = useState<ApiKey[]>([])
  const [loading, setLoading] = useState(true)
  const [createModalOpen, setCreateModalOpen] = useState(false)
  const [createLoading, setCreateLoading] = useState(false)
  const [newKeySecret, setNewKeySecret] = useState<string>('')
  const [createForm] = Form.useForm()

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
            <Input placeholder="e.g. Production API Key" prefix={<SearchOutlined />} />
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