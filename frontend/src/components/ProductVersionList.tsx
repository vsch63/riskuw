import { useState, useEffect } from 'react'
import { Table, Button, Tag, Modal, Spin, Divider, message } from 'antd'
import { ClockCircleOutlined, UserOutlined, UndoOutlined, EyeOutlined } from '@ant-design/icons'
import { api } from '../api/client'
import { ProductVersionDiff } from './ProductVersionDiff'
import { RollbackConfirmModal } from './RollbackConfirmModal'

interface Version {
  id: string
  version_number: number
  product_code: string
  created_at: string
  changed_by: string
  change_reason: string
  deleted_at?: string
  snapshot?: any
}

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

interface ProductVersionListProps {
  productCode: string
  onVersionCreated?: () => void
}

export function ProductVersionList({ productCode, onVersionCreated }: ProductVersionListProps) {
  const [versions, setVersions] = useState<Version[]>([])
  const [loading, setLoading] = useState(true)
  const [diffModalVisible, setDiffModalVisible] = useState(false)
  const [rollbackModalVisible, setRollbackModalVisible] = useState(false)
  const [selectedVersion, setSelectedVersion] = useState<Version | null>(null)
  const [diffData, setDiffData] = useState<DiffResponse | null>(null)
  const [diffLoading, setDiffLoading] = useState(false)
  const [rollbackLoading, setRollbackLoading] = useState(false)

  const loadVersions = async () => {
    setLoading(true)
    try {
      const r = await api.get(`/products/${productCode}/versions`)
      setVersions(Array.isArray(r.data) ? r.data : [])
    } catch (e: any) {
      message.error(e?.response?.data?.detail || 'Failed to load versions')
      setVersions([])
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    if (productCode) loadVersions()
  }, [productCode])

  const handleViewVersion = async (version: Version) => {
    setSelectedVersion(version)
    setDiffLoading(true)
    try {
      const r = await api.get(`/products/${productCode}/versions/diff`, {
        params: { from_version: version.version_number - 1, to_version: version.version_number }
      })
      setDiffData(r.data)
      setDiffModalVisible(true)
    } catch (e: any) {
      // If diff with previous fails, try getting the version itself
      try {
        const v = await api.get(`/products/${productCode}/versions/${version.version_number}`)
        setDiffData({
          from_version: version.version_number - 1,
          to_version: version.version_number,
          changes: [],
          total_changes: 0
        })
        setDiffModalVisible(true)
      } catch {
        message.error('Failed to load version details')
      }
    } finally {
      setDiffLoading(false)
    }
  }

  const handleViewDiff = async (version: Version) => {
    // For first version, there's no previous to diff against
    if (version.version_number === 1) {
      message.info('No previous version to compare with')
      return
    }
    await handleViewVersion(version)
  }

  const handleRollback = (version: Version) => {
    setSelectedVersion(version)
    setRollbackModalVisible(true)
  }

  const handleRollbackConfirm = async (reason: string) => {
    if (!selectedVersion) return
    setRollbackLoading(true)
    try {
      await api.post(`/products/${productCode}/versions/${selectedVersion.version_number}/rollback`, { reason })
      message.success(`Product rolled back to version ${selectedVersion.version_number}`)
      setRollbackModalVisible(false)
      loadVersions()
      onVersionCreated?.()
    } catch (e: any) {
      message.error(e?.response?.data?.detail || 'Rollback failed')
    } finally {
      setRollbackLoading(false)
    }
  }

  const formatDate = (dateStr: string) => {
    const date = new Date(dateStr)
    return date.toLocaleString(undefined, {
      year: 'numeric', month: 'short', day: 'numeric',
      hour: '2-digit', minute: '2-digit'
    })
  }

  const columns = [
    {
      title: 'Version',
      dataIndex: 'version_number',
      width: 100,
      render: (v: number) => <span style={{ fontFamily: 'var(--font-mono, monospace)', fontWeight: 600 }}>v{v}</span>,
    },
    {
      title: 'Date',
      dataIndex: 'created_at',
      width: 180,
      render: (v: string) => (
        <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
          <ClockCircleOutlined style={{ fontSize: 12, color: '#6b7280' }} />
          <span style={{ fontSize: 12 }}>{formatDate(v)}</span>
        </div>
      ),
    },
    {
      title: 'Author',
      dataIndex: 'changed_by',
      width: 140,
      render: (v: string) => (
        <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
          <UserOutlined style={{ fontSize: 12, color: '#6b7280' }} />
          <span style={{ fontSize: 12 }}>{v}</span>
        </div>
      ),
    },
    {
      title: 'Reason',
      dataIndex: 'change_reason',
      render: (v: string) => <span style={{ fontSize: 12, color: 'var(--slate-400)' }}>{v || '—'}</span>,
    },
    {
      title: 'Actions',
      width: 160,
      render: (_: any, record: Version) => (
        <div style={{ display: 'flex', gap: 8 }}>
          <Button
            size="small"
            icon={<EyeOutlined />}
            onClick={() => handleViewDiff(record)}
            disabled={record.version_number === 1}
            title="View diff with previous version"
          >
            Diff
          </Button>
          <Button
            size="small"
            danger
            icon={<UndoOutlined />}
            onClick={() => handleRollback(record)}
            title="Rollback to this version"
          >
            Rollback
          </Button>
        </div>
      ),
    },
  ]

  return (
    <div>
      <div style={{ fontSize: 13, color: '#6b7280', marginBottom: 16 }}>
        View and manage product configuration versions. Click <strong>Diff</strong> to compare with the previous version,
        or <strong>Rollback</strong> to restore a previous configuration.
      </div>

      {loading ? (
        <div style={{ display: 'flex', justifyContent: 'center', padding: 40 }}>
          <Spin size="large" />
        </div>
      ) : versions.length === 0 ? (
        <div style={{
          padding: '40px 20px',
          textAlign: 'center',
          background: 'var(--alpha-02)',
          border: '1px solid var(--alpha-07)',
          borderRadius: 10,
          color: '#6b7280',
        }}>
          <div style={{ fontSize: 14, marginBottom: 8 }}>No versions found</div>
          <div style={{ fontSize: 12 }}>Create a version by updating the product configuration.</div>
        </div>
      ) : (
        <Table
          dataSource={versions}
          columns={columns}
          rowKey="id"
          size="small"
          pagination={{ pageSize: 20, showSizeChanger: false }}
          locale={{ emptyText: 'No versions found' }}
        />
      )}

      {/* Diff Modal */}
      <Modal
        title={`Diff: v${diffData?.from_version} → v${diffData?.to_version}`}
        open={diffModalVisible}
        onCancel={() => { setDiffModalVisible(false); setSelectedVersion(null); setDiffData(null) }}
        width={900}
        footer={null}
        destroyOnHidden
      >
        <ProductVersionDiff diffData={diffData} loading={diffLoading} />
      </Modal>

      {/* Rollback Confirm Modal */}
      <RollbackConfirmModal
        open={rollbackModalVisible}
        onCancel={() => { setRollbackModalVisible(false); setSelectedVersion(null) }}
        onConfirm={handleRollbackConfirm}
        loading={rollbackLoading}
        selectedVersion={selectedVersion}
        diffData={diffData}
      />
    </div>
  )
}