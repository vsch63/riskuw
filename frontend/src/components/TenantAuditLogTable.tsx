import { useEffect, useState } from 'react'
import { Table, Tag, Button, Space, Select, Form, Spin, message, Pagination, Input, DatePicker, Alert } from 'antd'
import { SearchOutlined, ReloadOutlined, DownloadOutlined } from '@ant-design/icons'
import { api } from '../api/client'

const { Option } = Select
const { RangePicker } = DatePicker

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

const CATEGORIES = ['authentication', 'authorization', 'data_access', 'data_modification', 'configuration', 'api', 'system']
const OUTCOMES = ['success', 'failure', 'error']

function relTime(iso?: string): string {
  if (!iso) return '—'
  const diff = Math.floor((Date.now() - new Date(iso).getTime()) / 1000)
  if (diff < 60) return 'Just now'
  if (diff < 3600) return `${Math.floor(diff/60)}m ago`
  if (diff < 86400) return `${Math.floor(diff/3600)}h ago`
  if (diff < 7*86400) return `${Math.floor(diff/86400)}d ago`
  return new Date(iso).toLocaleDateString()
}

export function TenantAuditLogTable() {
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
  const [form] = Form.useForm()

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
        <Form form={form} layout="inline" onFinish={handleSearch} initialValues={filters} style={{ display: 'flex', gap: 12, flexWrap: 'wrap', alignItems: 'flex-end' }}>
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