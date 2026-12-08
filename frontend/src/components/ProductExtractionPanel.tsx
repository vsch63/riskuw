import { useState, useRef, useEffect } from 'react'
import {
  Button, Upload, Modal, Form, Input, InputNumber, Select, Table,
  Spin, Tag, Card, Divider, Collapse, Descriptions, message,
  Switch, DatePicker, Popconfirm, Tooltip, Space,
} from 'antd'
import {
  UploadOutlined, FileTextOutlined, CheckCircleOutlined,
  ExclamationCircleOutlined, EditOutlined, SaveOutlined,
  DeleteOutlined, EyeOutlined, DownloadOutlined,
} from '@ant-design/icons'
import { api, aiApi } from '../api/client'
import { Titled } from '../components/ColHint'

const { Option } = Select
const { TextArea } = Input
const { Panel } = Collapse
const { Item } = Form
const { Dragger } = Upload

// Types
interface ExtractionEvidence {
  field: string
  value: any
  source_text: string
  page: number | null
  confidence: number
}

interface ProductDraft {
  id: string
  filename: string
  status: string
  extracted_json: any
  evidence_links: ExtractionEvidence[] | null
  model_version: string | null
  reviewer_id: string | null
  approved_at: string | null
  created_at: string
}

interface ProductConfig {
  product_code: string
  product_name: string
  product_type: string
  category: string
  uw_method: string
  min_age: number
  max_age: number
  min_face_amount: number
  max_face_amount: number
  available_terms: number[] | null
  benefit_terms: number[] | null
  premium_terms: number[] | null
  exam_required: string
  non_medical_limit: number | null
  reinsurance_threshold: number | null
  max_issue_age: number | null
  stp_threshold: number | null
  refer_threshold: number | null
  decline_threshold: number | null
  is_guaranteed_issue: boolean
  is_group_product: boolean
  description: string | null
  uw_notes: string | null
  effective_date: string | null
  expire_date: string | null
  is_active: boolean
}

const PRODUCT_TYPES = ['INDIVIDUAL_TERM','WHOLE_LIFE','UNIVERSAL_LIFE','ENDOWMENT','GROUP_TERM','RIDER']
const CATEGORIES = ['Individual Life','Group Life','Health','Annuity','Investment Linked']
const UW_METHODS = ['FULL_UW','SIMPLIFIED','GUARANTEED_ISSUE','ACCELERATED']
const EXAM_OPTIONS = ['NONE','APS','MEDICAL']

const cardStyle: React.CSSProperties = {
  background: 'var(--alpha-02)',
  border: '1px solid var(--alpha-07)',
  borderRadius: 10, padding: '20px 24px', marginBottom: 16,
}

const secTitle: React.CSSProperties = {
  fontSize: 11, fontWeight: 600, color: '#6b7280',
  textTransform: 'uppercase', letterSpacing: '0.08em', marginBottom: 14,
}

// Confidence badge component
const ConfidenceBadge = ({ confidence }: { confidence: number }) => {
  const pct = Math.round(confidence * 100)
  let color = '#ef4444'
  if (pct >= 80) color = '#22c55e'
  else if (pct >= 60) color = '#fbbf24'
  return (
    <Tag color={color} style={{ fontSize: 10, fontWeight: 700, fontFamily: 'var(--font-mono, monospace)' }}>
      {pct}%
    </Tag>
  )
}

// Evidence popover content
const EvidencePopover = ({ evidence }: { evidence: ExtractionEvidence }) => {
  const displayText = evidence.source_text?.trim() || ''
  return (
    <div style={{ maxWidth: 400 }}>
      <div style={{ fontSize: 12, color: '#6b7280', marginBottom: 8 }}>
        <strong>Field:</strong> {evidence.field}
      </div>
      <div style={{ fontSize: 12, color: '#6b7280', marginBottom: 8 }}>
        <strong>Value:</strong> <code style={{ fontFamily: 'var(--font-mono, monospace)' }}>{JSON.stringify(evidence.value)}</code>
      </div>
      {evidence.page && (
        <div style={{ fontSize: 12, color: '#6b7280', marginBottom: 8 }}>
          <strong>Page/Section:</strong> {evidence.page}
        </div>
      )}
      <div style={{ fontSize: 11, color: '#4b5563', background: 'var(--alpha-02)', padding: 8, borderRadius: 6, whiteSpace: 'pre-wrap', maxHeight: 150, overflow: 'auto' }}>
        {displayText || 'No source text found'}
      </div>
    </div>
  )
}

// Main extraction panel component
export default function ProductExtractionPanel({ onExtractionComplete }: { onExtractionComplete?: () => void }) {
  const [uploading, setUploading] = useState(false)
  const [drafts, setDrafts] = useState<ProductDraft[]>([])
  const [loadingDrafts, setLoadingDrafts] = useState(false)
  const [reviewDraft, setReviewDraft] = useState<ProductDraft | null>(null)
  const [reviewLoading, setReviewLoading] = useState(false)
  const [editedConfig, setEditedConfig] = useState<ProductConfig | null>(null)
  const [saving, setSaving] = useState(false)
  const fileInputRef = useRef<HTMLInputElement>(null)
  const uploadingRef = useRef(false) // Guard against duplicate uploads
  const [reviewForm] = Form.useForm()
  // Track selected file for display with delete option
  const [selectedFile, setSelectedFile] = useState<File | null>(null)

  // Load drafts on mount
  useEffect(() => {
    loadDrafts()
  }, [])

  const loadDrafts = async () => {
    setLoadingDrafts(true)
    try {
      const r = await api.get('/products/drafts')
      setDrafts(Array.isArray(r.data) ? r.data : [])
    } catch {
      message.error('Failed to load drafts')
    } finally {
      setLoadingDrafts(false)
    }
  }

  // Handle file selection (show file with delete option before extraction)
  const handleFileSelect = (file: File) => {
    // Validate file type
    const allowedExtensions = ['.pdf', '.docx', '.doc']
    const fileExt = '.' + file.name.split('.').pop()?.toLowerCase()
    if (!allowedExtensions.includes(fileExt)) {
      message.error('Unsupported file type. Allowed: PDF, DOCX, DOC')
      return
    }
    // Validate file size (10MB)
    if (file.size > 10 * 1024 * 1024) {
      message.error('File too large. Maximum size: 10MB')
      return
    }
    setSelectedFile(file)
  }

  // Handle file upload/extraction
  const handleUpload = async () => {
    if (!selectedFile) {
      message.error('Please select a file first')
      return
    }
    // Guard against duplicate uploads
    if (uploadingRef.current) return
    uploadingRef.current = true
    setUploading(true)
    const formData = new FormData()
    formData.append('file', selectedFile)

    try {
      // Use aiApi (3 min timeout) for extraction since Ollama cold start can take 150s+
      const r = await aiApi.post('/products/extract-from-doc', formData, {
        headers: { 'Content-Type': 'multipart/form-data' },
      })
      console.log('Extraction response:', r.data) // DEBUG
      message.success('Extraction complete! Review the draft below.')
      loadDrafts()
      // Auto-open review for the new draft
      const draft = r.data
      if (draft?.draft_id) {
        setReviewDraft({
          id: draft.draft_id,
          filename: selectedFile.name,
          status: 'pending_review',
          extracted_json: draft.product_config,
          evidence_links: draft.evidence,
          model_version: draft.model_version,
          reviewer_id: null,
          approved_at: null,
          created_at: new Date().toISOString(),
        })
        // Ensure all fields have values (not null) for form initialValues
        const configWithDefaults = {
          ...draft.product_config,
          non_medical_limit: draft.product_config?.non_medical_limit ?? 500000,
          reinsurance_threshold: draft.product_config?.reinsurance_threshold ?? 5000000,
          max_issue_age: draft.product_config?.max_issue_age ?? 65,
          stp_threshold: draft.product_config?.stp_threshold ?? 50,
          refer_threshold: draft.product_config?.refer_threshold ?? 150,
          decline_threshold: draft.product_config?.decline_threshold ?? 300,
          available_terms: draft.product_config?.available_terms ?? [],
          benefit_terms: draft.product_config?.benefit_terms ?? [],
          premium_terms: draft.product_config?.premium_terms ?? [],
        }
        setEditedConfig(configWithDefaults)
        // Clear selected file after successful extraction
        setSelectedFile(null)
      } else {
        message.error('Extraction succeeded but no draft ID returned')
      }
    } catch (e: any) {
      console.error('Extraction error:', e) // DEBUG
      message.error(e?.response?.data?.detail || 'Extraction failed')
    } finally {
      setUploading(false)
      uploadingRef.current = false
    }
  }

  // Clear selected file
  const clearSelectedFile = () => {
    setSelectedFile(null)
  }

  // Open draft for review
  const openReview = async (draft: ProductDraft) => {
    setReviewLoading(true)
    try {
      const r = await api.get(`/products/drafts/${draft.id}`)
      const fullDraft = r.data
      setReviewDraft(fullDraft)
      // Ensure all fields have values for form initialValues
      const configWithDefaults = {
        ...fullDraft.extracted_json,
        non_medical_limit: fullDraft.extracted_json?.non_medical_limit ?? 500000,
        reinsurance_threshold: fullDraft.extracted_json?.reinsurance_threshold ?? 5000000,
        max_issue_age: fullDraft.extracted_json?.max_issue_age ?? 65,
        stp_threshold: fullDraft.extracted_json?.stp_threshold ?? 50,
        refer_threshold: fullDraft.extracted_json?.refer_threshold ?? 150,
        decline_threshold: fullDraft.extracted_json?.decline_threshold ?? 300,
        available_terms: fullDraft.extracted_json?.available_terms ?? [],
        benefit_terms: fullDraft.extracted_json?.benefit_terms ?? [],
        premium_terms: fullDraft.extracted_json?.premium_terms ?? [],
      }
      setEditedConfig(configWithDefaults)
      // Reset form to pick up new initialValues
      reviewForm.resetFields()
    } catch {
      message.error('Failed to load draft details')
    } finally {
      setReviewLoading(false)
    }
  }

  // Close review modal
  const closeReview = () => {
    setReviewDraft(null)
    setEditedConfig(null)
    reviewForm.resetFields()
  }

  // Update edited config
  const updateConfig = (field: string, value: any) => {
    setEditedConfig(prev => prev ? { ...prev, [field]: value } : null)
  }

  // Parse comma-separated terms
  const parseTerms = (s: string) => {
    if (!s?.trim()) return null
    return s.split(',').map(t => parseInt(t.trim())).filter(n => !isNaN(n))
  }

  // Format terms for display
  const formatTerms = (terms: number[] | null | undefined) => {
    if (!terms || !Array.isArray(terms)) return ''
    return terms.join(', ')
  }

  // Approve draft
  const handleApprove = async () => {
    if (!reviewDraft || !editedConfig) return

    const v = editedConfig
    const errs = []
    if (!v.product_name?.trim()) errs.push('Product Name is required')
    if (v.min_age >= v.max_age) errs.push('Min Age must be less than Max Age')
    if (v.min_face_amount >= v.max_face_amount) errs.push('Min Face must be less than Max Face')
    if (!(v.stp_threshold < v.refer_threshold && v.refer_threshold < v.decline_threshold))
      errs.push('Thresholds must satisfy: STP < Refer < Decline')
    if (errs.length) { errs.forEach(e => message.error(e)); return }

    setSaving(true)
    try {
      const payload = {
        ...v,
        product_code: v.product_code.trim().toUpperCase(),
        available_terms: parseTerms(formatTerms(v.available_terms)),
        benefit_terms: parseTerms(formatTerms(v.benefit_terms)),
        premium_terms: parseTerms(formatTerms(v.premium_terms)),
        effective_date: v.effective_date || null,
        expire_date: v.expire_date || null,
      }
      await api.post(`/products/drafts/${reviewDraft.id}/approve`, { final_config: payload })
      message.success(`Product ${payload.product_code} created from draft!`)
      closeReview()
      loadDrafts()
      onExtractionComplete?.()
    } catch (e: any) {
      message.error(e?.response?.data?.detail || 'Failed to approve draft')
    } finally {
      setSaving(false)
    }
  }

  // Reject draft
  const handleReject = async () => {
    if (!reviewDraft) return

    const reason = prompt('Enter rejection reason:')
    if (!reason) return

    try {
      await api.post(`/products/drafts/${reviewDraft.id}/reject`, null, {
        params: { reason },
      })
      message.success('Draft rejected')
      closeReview()
      loadDrafts()
    } catch (e: any) {
      message.error(e?.response?.data?.detail || 'Failed to reject draft')
    }
  }

  // Delete draft (only for non-approved)
  const handleDelete = async (draftId: string) => {
    if (!window.confirm('Delete this extraction draft? This cannot be undone.')) return
    try {
      await api.delete(`/products/drafts/${draftId}`)
      message.success('Draft deleted')
      loadDrafts()
    } catch (e: any) {
      message.error(e?.response?.data?.detail || 'Failed to delete draft')
    }
  }

  // Status badge
  const getStatusBadge = (status: string) => {
    const colors: Record<string, string> = {
      pending_review: 'orange',
      approved: 'green',
      rejected: 'red',
      archived: 'gray',
    }
    return <Tag color={colors[status] || 'gray'}>{status.replace('_', ' ')}</Tag>
  }

  // Confidence color
  const getConfidenceColor = (confidence: number) => {
    if (confidence >= 0.8) return 'success'
    if (confidence >= 0.6) return 'warning'
    return 'error'
  }

  // Filter evidence to show only meaningful entries (with actual source text found)
  const getFilteredEvidence = (evidence: ExtractionEvidence[] | null | undefined) => {
    if (!evidence) return []
    return evidence.filter(e => {
      const text = e.source_text?.trim()
      return text &&
        text !== "Inferred from document context / defaults" &&
        text.length > 0
    })
  }

  return (
    <div>
      {/* Upload Section */}
      <Card style={cardStyle} bordered={false}>
        <div style={secTitle}>AI Product Extraction</div>
        <div style={{ fontSize: 13, color: '#6b7280', marginBottom: 16 }}>
          Upload a product brochure, specification document, or term sheet (PDF/Word).
          The AI will extract structured product configuration for your review.
        </div>

        <Dragger
          onChange={({ file }) => {
            if (file.status === 'done' || file.status === 'removed') {
              // Don't auto-upload, just track selection
              return
            }
            if (file.originFileObj) {
              handleFileSelect(file.originFileObj)
            }
          }}
          accept=".pdf,.docx,.doc"
          multiple={false}
          style={{ border: '2px dashed var(--alpha-07)', borderRadius: 10, minHeight: 120 }}
        >
          <p className="ant-upload-drag-icon">
            <FileTextOutlined style={{ fontSize: 32, color: '#00d4aa' }} />
          </p>
          <p className="ant-upload-text">
            <strong>Drag & drop</strong> a PDF or Word document here, or click to browse
          </p>
          <p className="ant-upload-hint">
            Supported: .pdf, .docx, .doc · Max 10MB
          </p>
        </Dragger>

        {/* Show selected file with delete option */}
        {selectedFile && !uploading && (
          <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginTop: 16, padding: '12px 16px', background: 'var(--alpha-02)', border: '1px solid var(--alpha-07)', borderRadius: 8 }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
              <FileTextOutlined style={{ fontSize: 20, color: '#00d4aa' }} />
              <div>
                <div style={{ fontWeight: 500, color: 'var(--slate-200)' }}>{selectedFile.name}</div>
                <div style={{ fontSize: 12, color: '#6b7280' }}>{(selectedFile.size / 1024).toFixed(1)} KB</div>
              </div>
            </div>
            <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
              <Button type="primary" icon={<UploadOutlined />} loading={uploading} onClick={handleUpload} disabled={!selectedFile}>
                Extract
              </Button>
              <Button danger icon={<DeleteOutlined />} onClick={clearSelectedFile} disabled={uploading}>
                Remove
              </Button>
            </div>
          </div>
        )}

        {uploading && selectedFile && (
          <Spin tip="Extracting product configuration…" style={{ marginTop: 16 }} />
        )}
      </Card>

      {/* Drafts List */}
      <Card style={cardStyle} bordered={false}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 16 }}>
          <div style={secTitle}>Extraction Drafts</div>
          <Button size="small" icon={<DownloadOutlined />} onClick={loadDrafts} loading={loadingDrafts}>
            Refresh
          </Button>
        </div>

        {loadingDrafts ? (
          <div style={{ textAlign: 'center', padding: 24 }}><Spin /></div>
        ) : drafts.length === 0 ? (
          <div style={{ textAlign: 'center', padding: 32, color: '#6b7280' }}>
            No extraction drafts yet. Upload a document above to get started.
          </div>
        ) : (
          <Table
            dataSource={drafts}
            columns={[
              { title: 'Filename', dataIndex: 'filename', width: 200 },
              { title: 'Status', dataIndex: 'status', width: 120,
                render: (s: string) => getStatusBadge(s) },
              { title: 'Model', dataIndex: 'model_version', width: 150 },
              { title: 'Created', dataIndex: 'created_at', width: 160,
                render: (d: string) => d.slice(0, 16).replace('T', ' ') },
              { title: 'Reviewed By', dataIndex: 'reviewer_id', width: 120,
                render: (v: string | null) => v || <span style={{ color: '#6b7280' }}>—</span> },
              { title: 'Approved', dataIndex: 'approved_at', width: 160,
                render: (d: string | null) => d ? d.slice(0, 16).replace('T', ' ') : <span style={{ color: '#6b7280' }}>—</span> },
              { title: 'Action', width: 160,
                render: (_: any, d: ProductDraft) => (
                  <Space size={4}>
                    <Button
                      size="small"
                      type={d.status === 'pending_review' ? 'primary' : 'default'}
                      disabled={d.status !== 'pending_review'}
                      onClick={() => openReview(d)}
                    >
                      {d.status === 'pending_review' ? 'Review' : 'View'}
                    </Button>
                    {d.status !== 'approved' && (
                      <Button
                        size="small"
                        danger
                        icon={<DeleteOutlined />}
                        onClick={() => handleDelete(d.id)}
                      >
                        Delete
                      </Button>
                    )}
                  </Space>
                )},
            ]}
            rowKey="id"
            size="small"
            pagination={false}
          />
        )}
      </Card>

      {/* Review Modal */}
      <Modal
        title={reviewDraft ? `Review: ${reviewDraft.filename}` : 'Review Draft'}
        open={!!reviewDraft}
        onCancel={closeReview}
        width={1100}
        footer={reviewDraft && reviewDraft.status === 'pending_review' ? (
          <>
            <Button onClick={handleReject} danger style={{ marginRight: 8 }}>
              Reject
            </Button>
            <Button type="primary" icon={<SaveOutlined />} loading={saving} onClick={handleApprove}>
              Approve & Create Product
            </Button>
          </>
        ) : null}
        destroyOnClose
        maskClosable={false}
      >
        {reviewLoading ? (
          <div style={{ textAlign: 'center', padding: 40 }}><Spin size="large" /></div>
        ) : reviewDraft && !editedConfig ? (
          <div style={{ textAlign: 'center', padding: 40 }}>
            <Spin size="large" tip="Loading draft details…" />
          </div>
        ) : reviewDraft && editedConfig ? (
          <div style={{ maxHeight: '70vh', overflow: 'auto', minHeight: 400 }}>
            {/* Warnings */}
            {reviewDraft.evidence_links && (
              <div style={{ marginBottom: 16 }}>
                {reviewDraft.evidence_links
                  .filter(e => e.confidence < 0.6)
                  .map(e => (
                    <Tooltip
                      key={e.field}
                      title="Low confidence extraction - please verify this value"
                    >
                      <Tag color="warning" style={{ marginRight: 8, cursor: 'help' }}>
                        <ExclamationCircleOutlined /> Low confidence: {e.field} ({Math.round(e.confidence * 100)}%)
                      </Tag>
                    </Tooltip>
                  ))}
              </div>
            )}

            {/* Side-by-side: Evidence on left, Editable config on right */}
            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 24 }}>
              {/* Evidence Panel */}
              <Card title="Source Evidence" style={{ height: '100%' }}>
                {(() => {
                  const filteredEvidence = getFilteredEvidence(reviewDraft.evidence_links)
                  const hasOriginalEvidence = reviewDraft.evidence_links && reviewDraft.evidence_links.length > 0

                  if (filteredEvidence.length > 0) {
                    return (
                      <div style={{ maxHeight: 500, overflow: 'auto' }}>
                        <Table
                          dataSource={filteredEvidence}
                          columns={[
                        { title: 'Field', dataIndex: 'field', width: 180,
                          render: (v: string) => <span style={{ fontFamily: 'var(--font-mono, monospace)', fontSize: 11 }}>{v}</span> },
                        { title: 'Extracted Value', dataIndex: 'value', width: 150,
                          render: (v: any) => <code style={{ fontSize: 11 }}>{JSON.stringify(v)}</code> },
                        { title: 'Confidence', dataIndex: 'confidence', width: 100,
                          render: (v: number) => <ConfidenceBadge confidence={v} /> },
                        { title: 'Page', dataIndex: 'page', width: 60,
                          render: (v: number | null) => v ? <span style={{ fontSize: 11, color: '#6b7280' }}>{v}</span> : '—' },
                        { title: 'Source Text', dataIndex: 'source_text',
                          render: (text: string, record: ExtractionEvidence) => {
                            const displayText = text?.trim() || ''
                            return (
                              <Tooltip title={EvidencePopover({ evidence: { ...record, source_text: displayText } })}>
                                <span style={{ fontSize: 11, color: '#4b5563', cursor: 'help' }}>
                                  {displayText.slice(0, 80)}…
                                </span>
                              </Tooltip>
                            )
                          }},
                      ]}
                      rowKey="field"
                      size="small"
                      pagination={false}
                      scroll={{ y: 450 }}
                    />
                  </div>
                    )
                  }

                  if (hasOriginalEvidence) {
                    return (
                      <div style={{ textAlign: 'center', padding: 32, color: '#6b7280' }}>
                        No source text matches found for extracted fields.
                        <br />
                        <span style={{ fontSize: 12 }}>Fields were inferred from document context or defaults.</span>
                      </div>
                    )
                  }

                  return (
                    <div style={{ textAlign: 'center', padding: 32, color: '#6b7280' }}>
                      No evidence data available
                    </div>
                  )
                })()}
              </Card>

              {/* Editable Config Panel */}
              <Card title="Review & Edit Configuration" style={{ height: '100%' }}>
                <div style={{ maxHeight: 500, overflow: 'auto', paddingRight: 8 }}>
                  <Form form={reviewForm} layout="vertical" initialValues={editedConfig} requiredMark={false}>
                    {/* Identity */}
                    <div style={cardStyle}>
                      <div style={secTitle}>Product Identity</div>
                      <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 16 }}>
                        <Item name="product_code" label="Product Code *" rules={[{ required: true }]}>
                          <Input
                            style={{ textTransform: 'uppercase', fontFamily: 'var(--font-mono, monospace)' }}
                            onChange={e => updateConfig('product_code', e.target.value.toUpperCase())}
                          />
                        </Item>
                        <Item name="product_name" label="Product Name *" rules={[{ required: true }]}>
                          <Input onChange={e => updateConfig('product_name', e.target.value)} />
                        </Item>
                        <Item name="product_type" label="Product Type *">
                          <Select onChange={v => updateConfig('product_type', v)}>
                            {PRODUCT_TYPES.map(t => <Option key={t} value={t}>{t}</Option>)}
                          </Select>
                        </Item>
                        <Item name="category" label="Category *">
                          <Select onChange={v => updateConfig('category', v)}>
                            {CATEGORIES.map(c => <Option key={c} value={c}>{c}</Option>)}
                          </Select>
                        </Item>
                        <Item name="uw_method" label="UW Method *">
                          <Select onChange={v => updateConfig('uw_method', v)}>
                            {UW_METHODS.map(m => <Option key={m} value={m}>{m}</Option>)}
                          </Select>
                        </Item>
                      </div>
                    </div>

                    {/* Eligibility */}
                    <div style={cardStyle}>
                      <div style={secTitle}>Eligibility</div>
                      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(4, 1fr)', gap: 16 }}>
                        <Item name="min_age" label="Min Age">
                          <InputNumber min={0} max={99} style={{ width: '100%' }} onChange={v => updateConfig('min_age', v)} />
                        </Item>
                        <Item name="max_age" label="Max Age">
                          <InputNumber min={1} max={100} style={{ width: '100%' }} onChange={v => updateConfig('max_age', v)} />
                        </Item>
                        <Item name="min_face_amount" label="Min Face (₹)">
                          <InputNumber min={0} step={10000} style={{ width: '100%' }} onChange={v => updateConfig('min_face_amount', v)} />
                        </Item>
                        <Item name="max_face_amount" label="Max Face (₹)">
                          <InputNumber min={0} step={100000} style={{ width: '100%' }} onChange={v => updateConfig('max_face_amount', v)} />
                        </Item>
                      </div>
                    </div>

                    {/* Terms */}
                    <div style={cardStyle}>
                      <div style={secTitle}>Term Configuration</div>
                      <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr 1fr', gap: 16 }}>
                        <Item name="available_terms" label="Available Terms (comma-separated years)">
                          <Input
                            placeholder="e.g. 10,20,30"
                            onChange={e => updateConfig('available_terms', parseTerms(e.target.value))}
                          />
                        </Item>
                        <Item name="benefit_terms" label="Benefit Terms (comma-separated years)">
                          <Input
                            placeholder="e.g. 10,20,30"
                            onChange={e => updateConfig('benefit_terms', parseTerms(e.target.value))}
                          />
                        </Item>
                        <Item name="premium_terms" label="Premium Terms (comma-separated years)">
                          <Input
                            placeholder="e.g. 10,20,30"
                            onChange={e => updateConfig('premium_terms', parseTerms(e.target.value))}
                          />
                        </Item>
                      </div>
                      <div style={{ marginTop: 16, display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 16 }}>
                        <Item name="exam_required" label="Exam Required">
                          <Select onChange={v => updateConfig('exam_required', v)}>
                            {EXAM_OPTIONS.map(e => <Option key={e} value={e}>{e}</Option>)}
                          </Select>
                        </Item>
                      </div>
                    </div>

                    {/* Financial Limits */}
                    <div style={cardStyle}>
                      <div style={secTitle}>Financial Limits</div>
                      <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr 1fr', gap: 16 }}>
                        <Item name="non_medical_limit" label="Non-Medical Limit (₹)">
                          <InputNumber min={0} step={50000} style={{ width: '100%' }} onChange={v => updateConfig('non_medical_limit', v)} />
                        </Item>
                        <Item name="reinsurance_threshold" label="Reinsurance Threshold (₹)">
                          <InputNumber min={0} step={500000} style={{ width: '100%' }} onChange={v => updateConfig('reinsurance_threshold', v)} />
                        </Item>
                        <Item name="max_issue_age" label="Max Issue Age">
                          <InputNumber min={1} max={100} style={{ width: '100%' }} onChange={v => updateConfig('max_issue_age', v)} />
                        </Item>
                      </div>
                    </div>

                    {/* Decision Thresholds */}
                    <div style={cardStyle}>
                      <div style={secTitle}>Decision Thresholds</div>
                      <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr 1fr', gap: 16 }}>
                        <Item name="stp_threshold" label={<><span style={{ color: '#22c55e' }}>STP Threshold</span></>}>
                          <InputNumber min={0} max={200} style={{ width: '100%' }} onChange={v => updateConfig('stp_threshold', v)} />
                        </Item>
                        <Item name="refer_threshold" label={<><span style={{ color: '#fbbf24' }}>Refer Threshold</span></>}>
                          <InputNumber min={0} max={400} style={{ width: '100%' }} onChange={v => updateConfig('refer_threshold', v)} />
                        </Item>
                        <Item name="decline_threshold" label={<><span style={{ color: '#ef4444' }}>Decline Threshold</span></>}>
                          <InputNumber min={50} max={1000} style={{ width: '100%' }} onChange={v => updateConfig('decline_threshold', v)} />
                        </Item>
                      </div>
                    </div>

                    {/* Validity */}
                    <div style={cardStyle}>
                      <div style={secTitle}>Product Validity</div>
                      <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr 1fr', gap: 16 }}>
                        <Item name="effective_date" label="Effective Date">
                          <DatePicker onChange={(d) => updateConfig('effective_date', d?.format('YYYY-MM-DD'))} />
                        </Item>
                        <Item name="expire_date" label="Expire Date">
                          <DatePicker onChange={(d) => updateConfig('expire_date', d?.format('YYYY-MM-DD'))} />
                        </Item>
                        <Item name="is_active" label="Product Active" valuePropName="checked">
                          <Switch checkedChildren="Active" unCheckedChildren="Inactive" onChange={v => updateConfig('is_active', v)} />
                        </Item>
                      </div>
                    </div>

                    {/* Additional Settings */}
                    <div style={cardStyle}>
                      <div style={secTitle}>Additional Settings</div>
                      <div style={{ display: 'flex', gap: 24, marginBottom: 16 }}>
                        <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                          <Item name="is_guaranteed_issue" valuePropName="checked" noStyle>
                            <Switch onChange={v => updateConfig('is_guaranteed_issue', v)} />
                          </Item>
                          <span style={{ fontSize: 13, color: 'var(--slate-400)' }}>Guaranteed Issue</span>
                        </div>
                        <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                          <Item name="is_group_product" valuePropName="checked" noStyle>
                            <Switch onChange={v => updateConfig('is_group_product', v)} />
                          </Item>
                          <span style={{ fontSize: 13, color: 'var(--slate-400)' }}>Group Product</span>
                        </div>
                      </div>
                      <Item name="description" label="Product Description">
                        <TextArea rows={3} onChange={e => updateConfig('description', e.target.value)} />
                      </Item>
                      <Item name="uw_notes" label="UW Notes / Exam Notes">
                        <TextArea rows={2} onChange={e => updateConfig('uw_notes', e.target.value)} />
                      </Item>
                    </div>
                  </Form>
                </div>
              </Card>
            </div>
          </div>
        ) : (
          <div style={{ textAlign: 'center', padding: 40, color: '#ef4444' }}>
            <ExclamationCircleOutlined style={{ fontSize: 24, marginBottom: 8 }} />
            <div>Unable to load review content. Please try again.</div>
            <Button type="primary" size="small" style={{ marginTop: 16 }} onClick={closeReview}>
              Close
            </Button>
          </div>
        )}
      </Modal>
    </div>
  )
}