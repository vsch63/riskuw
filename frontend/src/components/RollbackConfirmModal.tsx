import { Modal, Form, Input, Button, Tag, Divider, Table } from 'antd'
import { ClockCircleOutlined, UserOutlined } from '@ant-design/icons'

const { TextArea } = Input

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

interface Version {
  id: string
  version_number: number
  product_code: string
  created_at: string
  changed_by: string
  change_reason: string
  deleted_at?: string
}

interface RollbackConfirmModalProps {
  open: boolean
  onCancel: () => void
  onConfirm: (reason: string) => void
  loading?: boolean
  selectedVersion: Version | null
  diffData: DiffResponse | null
}

const formatDate = (dateStr: string) => {
  const date = new Date(dateStr)
  return date.toLocaleString(undefined, {
    year: 'numeric', month: 'short', day: 'numeric',
    hour: '2-digit', minute: '2-digit'
  })
}

export function RollbackConfirmModal({
  open,
  onCancel,
  onConfirm,
  loading = false,
  selectedVersion,
  diffData,
}: RollbackConfirmModalProps) {
  const [form] = Form.useForm()

  const handleFinish = (values: { reason: string }) => {
    onConfirm(values.reason)
  }

  if (!selectedVersion) return null

  const changeColors: Record<string, string> = {
    added: '#22c55e',
    removed: '#ef4444',
    changed: '#fbbf24',
  }

  return (
    <Modal
      title={`Rollback to version ${selectedVersion.version_number}`}
      open={open}
      onCancel={onCancel}
      width={600}
      destroyOnHidden
      footer={null}
      centered
    >
      <Form form={form} layout="vertical" onFinish={handleFinish}>
        <div style={{ padding: '0 8px' }}>
          {/* Version info */}
          <div style={{
            marginBottom: 16,
            padding: 12,
            background: 'var(--alpha-02)',
            border: '1px solid var(--alpha-07)',
            borderRadius: 8
          }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 8 }}>
              <ClockCircleOutlined style={{ fontSize: 12, color: '#6b7280' }} />
              <span style={{ fontSize: 12, color: 'var(--slate-400)' }}>
                {formatDate(selectedVersion.created_at)}
              </span>
              <UserOutlined style={{ fontSize: 12, color: '#6b7280', marginLeft: 16 }} />
              <span style={{ fontSize: 12, color: 'var(--slate-400)' }}>
                {selectedVersion.changed_by}
              </span>
            </div>
            <div style={{ fontSize: 12, color: 'var(--slate-400)' }}>
              Reason: <strong style={{ color: 'var(--slate-200)' }}>{selectedVersion.change_reason || '—'}</strong>
            </div>
          </div>

          {/* Diff preview */}
          {diffData && diffData.changes.length > 0 && (
            <>
              <div style={{ fontSize: 12, color: '#6b7280', marginBottom: 8 }}>
                Changes to be restored (v{diffData.from_version} → v{diffData.to_version}):
              </div>
              <div style={{
                maxHeight: '30vh',
                overflow: 'auto',
                marginBottom: 16,
                background: 'var(--alpha-02)',
                border: '1px solid var(--alpha-07)',
                borderRadius: 8,
                padding: 8
              }}>
                <Table
                  dataSource={diffData.changes.slice(0, 10)}
                  columns={[
                    {
                      title: 'Field',
                      dataIndex: 'field',
                      width: 200,
                      render: (v: string) => (
                        <span style={{ fontFamily: 'var(--font-mono, monospace)', fontSize: 11 }}>{v}</span>
                      ),
                    },
                    {
                      title: 'Old Value',
                      dataIndex: 'old_value',
                      render: (v: any, record: DiffChange) => {
                        if (record.change_type === 'added') return <span style={{ color: '#6b7280' }}>—</span>
                        return <span style={{ fontFamily: 'var(--font-mono, monospace)', fontSize: 11, color: '#ef4444' }}>{JSON.stringify(v)}</span>
                      },
                    },
                    {
                      title: 'New Value',
                      dataIndex: 'new_value',
                      render: (v: any, record: DiffChange) => {
                        if (record.change_type === 'removed') return <span style={{ color: '#6b7280' }}>—</span>
                        return <span style={{ fontFamily: 'var(--font-mono, monospace)', fontSize: 11, color: '#22c55e' }}>{JSON.stringify(v)}</span>
                      },
                    },
                    {
                      title: 'Change',
                      dataIndex: 'change_type',
                      width: 80,
                      render: (v: string) => (
                        <Tag color={changeColors[v as keyof typeof changeColors] || 'default'} style={{ fontSize: 10 }}>{v}</Tag>
                      ),
                    },
                  ]}
                  rowKey={(_, i) => i}
                  size="small"
                  pagination={false}
                  bordered={false}
                />
                {diffData.changes.length > 10 && (
                  <div style={{ textAlign: 'center', marginTop: 8, fontSize: 11, color: '#6b7280' }}>
                    +{diffData.changes.length - 10} more changes
                  </div>
                )}
              </div>
              <Divider style={{ margin: '16px 0' }} />
            </>
          )}

          <div style={{ fontSize: 13, color: '#6b7280', marginBottom: 16 }}>
            This will restore the product configuration from version <strong>v{selectedVersion.version_number}</strong>
            and create a new version with the restored settings. The current configuration will be preserved in version history.
          </div>

          <Form.Item
            name="reason"
            label="Reason for rollback *"
            rules={[{ required: true, message: 'Please provide a reason for the rollback' }]}
          >
            <TextArea
              rows={3}
              placeholder="e.g. Reverting threshold changes from v3 due to adverse experience"
            />
          </Form.Item>

          <div style={{ display: 'flex', gap: 10, justifyContent: 'flex-end', marginTop: 24 }}>
            <Button onClick={onCancel}>Cancel</Button>
            <Button type="primary" danger loading={loading} htmlType="submit">
              Confirm Rollback
            </Button>
          </div>
        </div>
      </Form>
    </Modal>
  )
}

export default RollbackConfirmModal