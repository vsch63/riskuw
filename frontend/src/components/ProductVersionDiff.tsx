import { Table, Tag, Divider, Spin, Empty } from 'antd'

interface DiffChange {
  field: string
  old_value: any
  new_value: any
  change_type: 'added' | 'removed' | 'changed'
}

interface DiffResponse {
  from_version: number
  to_version: number
  changes: DiffChange[]
  total_changes: number
}

interface ProductVersionDiffProps {
  diffData: DiffResponse | null
  loading?: boolean
}

export function ProductVersionDiff({ diffData, loading = false }: ProductVersionDiffProps) {
  if (loading) {
    return (
      <div style={{ display: 'flex', justifyContent: 'center', padding: 40 }}>
        <Spin size="large" data-testid="loading-spin" />
      </div>
    )
  }

  if (!diffData || diffData.changes.length === 0) {
    return (
      <Empty
        image={Empty.PRESENTED_IMAGE_SIMPLE}
        description="No changes between these versions."
        style={{ padding: 40 }}
      />
    )
  }

  const changeColors: Record<string, string> = {
    added: '#22c55e',
    removed: '#ef4444',
    changed: '#fbbf24',
  }

  return (
    <div style={{ maxHeight: '60vh', overflow: 'auto', padding: '0 8px' }}>
      <Table
        dataSource={diffData.changes}
        columns={[
          {
            title: 'Field',
            dataIndex: 'field',
            width: 300,
            render: (v: string) => (
              <span style={{ fontFamily: 'var(--font-mono, monospace)', fontSize: 12 }}>{v}</span>
            ),
          },
          {
            title: 'Old Value',
            dataIndex: 'old_value',
            render: (v: any, record: DiffChange) => {
              if (record.change_type === 'added') {
                return <span style={{ color: '#6b7280' }}>—</span>
              }
              return (
                <span style={{ fontFamily: 'var(--font-mono, monospace)', fontSize: 12, color: '#ef4444' }}>
                  {JSON.stringify(v)}
                </span>
              )
            },
          },
          {
            title: 'New Value',
            dataIndex: 'new_value',
            render: (v: any, record: DiffChange) => {
              if (record.change_type === 'removed') {
                return <span style={{ color: '#6b7280' }}>—</span>
              }
              return (
                <span style={{ fontFamily: 'var(--font-mono, monospace)', fontSize: 12, color: '#22c55e' }}>
                  {JSON.stringify(v)}
                </span>
              )
            },
          },
          {
            title: 'Change',
            dataIndex: 'change_type',
            width: 100,
            render: (v: string) => (
              <Tag
                color={changeColors[v as keyof typeof changeColors] || 'default'}
                style={{ fontSize: 11 }}
              >
                {v}
              </Tag>
            ),
          },
        ]}
        rowKey={(_, i) => i}
        size="small"
        pagination={false}
        bordered
      />
      <Divider style={{ margin: '16px 0' }} />
      <div style={{ fontSize: 12, color: '#6b7280' }}>
        Total changes: <strong>{diffData.total_changes}</strong>
      </div>
    </div>
  )
}

export default ProductVersionDiff