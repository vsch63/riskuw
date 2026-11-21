import React, { useEffect, useState } from 'react'
import { Table, Button, Modal, message, Tag, Tooltip, Spin, Badge } from 'antd'
import { ReloadOutlined, FileTextOutlined } from '@ant-design/icons'
import { outboxAPI } from '../api/client'

interface DeadLetter {
  id: string
  tenant_id: string
  aggregate_type: string
  aggregate_id: string
  event_type: string
  payload: Record<string, unknown>
  idempotency_key: string
  status: string
  retry_count: number
  next_retry_at: string | null
  last_error: string | null
  created_at: string
  processed_at: string | null
}

interface OutboxDeadLetterPageProps {}

export const OutboxDeadLetterPage: React.FC<OutboxDeadLetterPageProps> = () => {
  const [deadLetters, setDeadLetters] = useState<DeadLetter[]>([])
  const [loading, setLoading] = useState(true)
  const [total, setTotal] = useState(0)
  const [page, setPage] = useState(1)
  const [pageSize, setPageSize] = useState(50)

  const [payloadModalVisible, setPayloadModalVisible] = useState(false)
  const [selectedPayload, setSelectedPayload] = useState<Record<string, unknown> | null>(null)
  const [retryingId, setRetryingId] = useState<string | null>(null)

  const fetchDeadLetters = async () => {
    setLoading(true)
    try {
      const response = await outboxAPI.getDeadLetters({ page, pageSize })
      setDeadLetters(response.data.dead_letters)
      setTotal(response.data.total)
    } catch (error) {
      message.error('Failed to load dead letters')
      console.error(error)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    fetchDeadLetters()
  }, [page, pageSize])

  const handleRetry = async (id: string) => {
    setRetryingId(id)
    try {
      await outboxAPI.retryDeadLetter(id)
      message.success('Event queued for retry')
      fetchDeadLetters()
    } catch (error) {
      message.error('Failed to queue retry')
      console.error(error)
    } finally {
      setRetryingId(null)
    }
  }

  const handleViewPayload = (payload: Record<string, unknown>) => {
    setSelectedPayload(payload)
    setPayloadModalVisible(true)
  }

  const columns = [
    {
      title: 'Event Type',
      dataIndex: 'event_type',
      key: 'event_type',
      width: 180,
    },
    {
      title: 'Aggregate',
      dataIndex: 'aggregate_type',
      key: 'aggregate',
      width: 120,
      render: (_, record: DeadLetter) => (
        <span>{record.aggregate_type}: {record.aggregate_id?.slice(0, 8)}...</span>
      ),
    },
    {
      title: 'Idempotency Key',
      dataIndex: 'idempotency_key',
      key: 'idempotency_key',
      width: 200,
      ellipsis: true,
    },
    {
      title: 'Retry Count',
      dataIndex: 'retry_count',
      key: 'retry_count',
      width: 100,
      align: 'center',
      render: (count: number) => (
        <Badge count={count} color={count >= 5 ? 'red' : 'orange'} />
      ),
    },
    {
      title: 'Last Error',
      dataIndex: 'last_error',
      key: 'last_error',
      width: 250,
      ellipsis: true,
      render: (error: string | null) => (
        <Tooltip title={error || 'No error'}>
          {error ? error.slice(0, 50) + '...' : '—'}
        </Tooltip>
      ),
    },
    {
      title: 'Created At',
      dataIndex: 'created_at',
      key: 'created_at',
      width: 180,
      render: (dateStr: string) => new Date(dateStr).toLocaleString(),
    },
    {
      title: 'Payload',
      key: 'payload_view',
      width: 80,
      align: 'center',
      render: (_: unknown, record: DeadLetter) => (
        <Button
          type="text"
          icon={<FileTextOutlined />}
          size="small"
          onClick={() => handleViewPayload(record.payload)}
        >
          View
        </Button>
      ),
    },
    {
      title: 'Actions',
      key: 'actions',
      width: 120,
      align: 'center',
      render: (_: unknown, record: DeadLetter) => (
        <Button
          type="primary"
          icon={<ReloadOutlined />}
          size="small"
          loading={retryingId === record.id}
          onClick={() => handleRetry(record.id)}
          disabled={retryingId === record.id}
        >
          Retry
        </Button>
      ),
    },
  ]

  return (
    <div style={{ padding: '24px' }}>
      <h2 style={{ marginBottom: '16px' }}>Outbox Dead Letters</h2>
      <p style={{ color: '#999', marginBottom: '24px' }}>
        Events that failed delivery after maximum retries. Click Retry to re-queue for delivery.
      </p>

      <Table
        columns={columns}
        dataSource={deadLetters}
        rowKey="id"
        loading={loading}
        pagination={{
          current: page,
          pageSize,
          total,
          showSizeChanger: true,
          onChange: (p, ps) => {
            setPage(p)
            setPageSize(ps)
          },
        }}
              />

      {/* Payload Modal */}
      <Modal
        title="Event Payload"
        open={payloadModalVisible}
        onCancel={() => setPayloadModalVisible(false)}
        footer={null}
        width={800}
      >
        {selectedPayload && (
          <pre style={{
            background: '#f5f5f5',
            padding: '16px',
            borderRadius: '4px',
            maxHeight: '60vh',
            overflow: 'auto',
            fontSize: '12px',
            lineHeight: '1.5'
          }}>
            {JSON.stringify(selectedPayload, null, 2)}
          </pre>
        )}
      </Modal>
    </div>
  )
}