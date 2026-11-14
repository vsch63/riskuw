import { useEffect, useState, useCallback } from 'react'
import {
  Tabs, Table, Tag, Button, Modal, Form, Input, Select,
  Spin, Badge, Tooltip, Divider, message, Card, Descriptions,
  Avatar, Popconfirm, Space, Alert, Collapse, Typography, Radio,
} from 'antd'
import {
  SearchOutlined, ReloadOutlined, FileTextOutlined, CheckCircleOutlined,
  CloseCircleOutlined, WarningOutlined, ExclamationCircleOutlined,
  InfoCircleOutlined, EyeOutlined, EditOutlined, DeleteOutlined,
  DownloadOutlined, UploadOutlined, PaperClipOutlined, ClockCircleOutlined,
  SafetyOutlined, DatabaseOutlined, CodeOutlined, UserOutlined,
} from '@ant-design/icons'
import { api, apiErrorMessage, claimsAPI } from '../api/client'
import { useCurrency } from '../context/CurrencyContext'
import type {
  UnderwritingSnapshot, PolicyDeclaration, RuleResult, ClaimDocument,
  ClaimEvidence, EvidenceComparison, ClaimReviewCase, AuditEvent,
  FullTraceResponse,
} from '../types'

const { Option } = Select
const { TextArea } = Input
const { Panel } = Collapse
const { Title, Text, Paragraph } = Typography

const comparisonResultColor = (result?: string) => {
  if (!result) return 'default'
  if (result === 'MATCH') return 'success'
  if (result === 'CONFIRMED_DISCREPANCY') return 'error'
  if (result === 'NEEDS_REVIEW') return 'warning'
  if (result === 'NOT_MATERIAL') return 'purple'
  return 'default'
}

const reviewCaseStatusColor = (status?: string) => {
  if (!status) return 'default'
  if (status === 'CLOSED') return 'success'
  if (status === 'APPROVED') return 'success'
  if (status === 'IN_REVIEW') return 'processing'
  if (status === 'PENDING_APPROVAL') return 'warning'
  if (status === 'OPEN') return 'default'
  if (status === 'RETURNED') return 'error'
  return 'default'
}

const comparisonStatusColor = (status?: string) => {
  if (!status) return 'default'
  if (status === 'CONFIRMED') return 'success'
  if (status === 'DISMISSED') return 'default'
  if (status === 'ESCALATED') return 'error'
  if (status === 'PENDING') return 'warning'
  return 'default'
}

const priorityColor = (p?: string) => {
  if (!p) return 'default'
  if (p === 'URGENT') return 'error'
  if (p === 'HIGH') return 'warning'
  if (p === 'NORMAL') return 'default'
  if (p === 'LOW') return 'purple'
  return 'default'
}

export default function ClaimsWorkspacePage() {
  const { fmt } = useCurrency()
  const [searchMode, setSearchMode] = useState<'claimId' | 'policyNumber'>('claimId')
  const [searchValue, setSearchValue] = useState<string>('')
  const [claimId, setClaimId] = useState<string>('')
  const [policyId, setPolicyId] = useState<string>('')
  const [trace, setTrace] = useState<FullTraceResponse | null>(null)
  const [loading, setLoading] = useState(false)
  const [activeTab, setActiveTab] = useState('trace')

  // Modals
  const [comparisonModal, setComparisonModal] = useState<{ open: boolean; declaration?: PolicyDeclaration; evidence?: ClaimEvidence }>({ open: false })
  const [reviewCaseModal, setReviewCaseModal] = useState<{ open: boolean; case?: ClaimReviewCase }>({ open: false })
  const [docUploadModal, setDocUploadModal] = useState(false)
  const [evidenceModal, setEvidenceModal] = useState<{ open: boolean; evidence?: ClaimEvidence; document?: ClaimDocument }>({ open: false })

  // Forms
  const [comparisonForm] = Form.useForm()
  const [reviewCaseForm] = Form.useForm()

  const loadTraceByClaimId = useCallback(async (id: string) => {
    if (!id.trim()) return
    setLoading(true)
    try {
      const res = await claimsAPI.getFullTrace(id.trim())
      setTrace(res.data)
      setClaimId(id.trim())
      setPolicyId('')
    } catch (err) {
      message.error(apiErrorMessage(err, 'Failed to load claims trace'))
      setTrace(null)
      setClaimId('')
    } finally {
      setLoading(false)
    }
  }, [])

  const loadTraceByPolicyNumber = useCallback(async (policyNumber: string) => {
    if (!policyNumber.trim()) return
    setLoading(true)
    try {
      // First look up the claim by policy number
      const lookupRes = await claimsAPI.getByPolicyNumber(policyNumber.trim())
      const claimIdFromPolicy = lookupRes.data.claim_id
      const policyIdFromLookup = lookupRes.data.policy_id

      // Store policy ID so Documents tab can work even without claim
      if (policyIdFromLookup) {
        setPolicyId(policyIdFromLookup)
      }

      if (!claimIdFromPolicy) {
        message.warning('Policy found but no claim linked to it yet — you can upload documents to create a claim')
        setTrace(null)
        setClaimId('')
        return
      }
      // Now load the full trace using the claim ID
      setClaimId(claimIdFromPolicy)
      const traceRes = await claimsAPI.getFullTrace(claimIdFromPolicy)
      setTrace(traceRes.data)
    } catch (err) {
      message.error(apiErrorMessage(err, 'Failed to load claims trace'))
      setTrace(null)
      setClaimId('')
      setPolicyId('')
    } finally {
      setLoading(false)
    }
  }, [])

  const loadTrace = useCallback(async () => {
    if (searchMode === 'claimId') {
      await loadTraceByClaimId(searchValue)
    } else {
      await loadTraceByPolicyNumber(searchValue)
    }
  }, [searchMode, searchValue, loadTraceByClaimId, loadTraceByPolicyNumber])

  useEffect(() => {
    loadTrace()
  }, [loadTrace])

  const handleSearch = () => {
    loadTrace()
  }

  const handleKeyPress = (e: React.KeyboardEvent) => {
    if (e.key === 'Enter') handleSearch()
  }

  const handleModeChange = (mode: 'claimId' | 'policyNumber') => {
    setSearchMode(mode)
    setSearchValue('')
    setClaimId('')
    setPolicyId('')
    setTrace(null)
  }

  const formatJson = (val: any) => {
    if (val === null || val === undefined) return '-'
    if (typeof val === 'object') return JSON.stringify(val, null, 2)
    return String(val)
  }

  const renderSnapshotTab = () => {
    if (!trace?.snapshot) {
      return (
        <Alert message="No underwriting snapshot found for this policy" type="info" showIcon />
      )
    }

    const s = trace.snapshot
    return (
      <Card>
        <Descriptions title="Underwriting Snapshot" column={3} size="small" layout="vertical">
          <Descriptions.Item label="Snapshot ID">{s.id}</Descriptions.Item>
          <Descriptions.Item label="Policy ID">{s.policy_id}</Descriptions.Item>
          <Descriptions.Item label="Application ID">{s.application_id}</Descriptions.Item>
          <Descriptions.Item label="UW Case ID">{s.uw_case_id || '-'}</Descriptions.Item>
          <Descriptions.Item label="UW Decision ID">{s.uw_decision_id || '-'}</Descriptions.Item>
          <Descriptions.Item label="Product Code">{s.product_code}</Descriptions.Item>
          <Descriptions.Item label="Product Version">{s.product_version || '-'}</Descriptions.Item>
          <Descriptions.Item label="Rule Bundle ID">{s.rule_bundle_id || '-'}</Descriptions.Item>
          <Descriptions.Item label="Rule Bundle Version">{s.rule_bundle_version || '-'}</Descriptions.Item>
          <Descriptions.Item label="Outcome">
            <Tag color={comparisonResultColor(s.outcome)}>{s.outcome}</Tag>
          </Descriptions.Item>
          <Descriptions.Item label="Risk Class">{s.risk_class || '-'}</Descriptions.Item>
          <Descriptions.Item label="Premium Loading %">{s.premium_loading_pct !== undefined ? `${s.premium_loading_pct}%` : '-'}</Descriptions.Item>
          <Descriptions.Item label="Exclusions">{s.exclusions.length > 0 ? s.exclusions.join(', ') : 'None'}</Descriptions.Item>
          <Descriptions.Item label="Conditions">{s.conditions.length > 0 ? s.conditions.join(', ') : 'None'}</Descriptions.Item>
          <Descriptions.Item label="Input Hash">{s.input_hash}</Descriptions.Item>
          <Descriptions.Item label="Issue Date">{s.issue_date}</Descriptions.Item>
          <Descriptions.Item label="Created At">{new Date(s.created_at).toLocaleString()}</Descriptions.Item>
          <Descriptions.Item label="Created By">{s.created_by}</Descriptions.Item>
          <Descriptions.Item label="Immutable">{s.is_immutable ? 'Yes' : 'No'}</Descriptions.Item>
          <Descriptions.Item label="Corrected At">{s.corrected_at ? new Date(s.corrected_at).toLocaleString() : '-'}</Descriptions.Item>
          <Descriptions.Item label="Corrected By">{s.corrected_by || '-'}</Descriptions.Item>
          <Descriptions.Item label="Correction Reason">{s.correction_reason || '-'}</Descriptions.Item>
        </Descriptions>
      </Card>
    )
  }

  const renderDeclarationsTab = () => {
    if (!trace?.declarations.length) {
      return <Alert message="No policy declarations found" type="info" showIcon />
    }

    const columns = [
      { title: 'Question ID', dataIndex: 'question_id', key: 'question_id', width: 150 },
      { title: 'Question Text', dataIndex: 'question_text', key: 'question_text', width: 250 },
      { title: 'Category', dataIndex: 'question_category', key: 'question_category', width: 120 },
      {
        title: 'Response Value',
        dataIndex: 'response_value',
        key: 'response_value',
        render: (val: any) => <pre style={{ fontSize: 12, maxHeight: 100, overflow: 'auto' }}>{formatJson(val)}</pre>,
      },
      {
        title: 'Response Display',
        dataIndex: 'response_display',
        key: 'response_display',
      },
      { title: 'Captured At', dataIndex: 'captured_at', key: 'captured_at', render: (v: string) => new Date(v).toLocaleString(), width: 180 },
      { title: 'Channel', dataIndex: 'capture_channel', key: 'capture_channel', width: 100 },
      {
        title: 'Source',
        dataIndex: 'source_document_id',
        key: 'source_document_id',
        render: (v: string, record: PolicyDeclaration) => v ? `${v}${record.source_page_ref ? ` (p.${record.source_page_ref})` : ''}` : '-',
      },
    ]

    return (
      <Table
        columns={columns}
        dataSource={trace.declarations}
        rowKey="id"
        pagination={{ pageSize: 20 }}
        size="middle"
      />
    )
  }

  const renderRuleResultsTab = () => {
    if (!trace?.rule_results.length) {
      return <Alert message="No rule evaluation results found" type="info" showIcon />
    }

    const columns = [
      { title: 'Rule ID', dataIndex: 'rule_id', key: 'rule_id', width: 180 },
      { title: 'Version', dataIndex: 'rule_version', key: 'rule_version', width: 80 },
      { title: 'Bundle ID', dataIndex: 'rule_bundle_id', key: 'rule_bundle_id', width: 150 },
      { title: 'Category', dataIndex: 'rule_category', key: 'rule_category', width: 120 },
      {
        title: 'Inputs',
        dataIndex: 'inputs_json',
        key: 'inputs_json',
        render: (val: any) => <pre style={{ fontSize: 11, maxHeight: 80, overflow: 'auto' }}>{formatJson(val)}</pre>,
      },
      {
        title: 'Result',
        dataIndex: 'result_json',
        key: 'result_json',
        render: (val: any) => <pre style={{ fontSize: 11, maxHeight: 80, overflow: 'auto' }}>{formatJson(val)}</pre>,
      },
      { title: 'Rationale', dataIndex: 'rationale', key: 'rationale', width: 200 },
      { title: 'Evaluated At', dataIndex: 'evaluated_at', key: 'evaluated_at', render: (v: string) => new Date(v).toLocaleString(), width: 180 },
      { title: 'Evaluated By', dataIndex: 'evaluated_by', key: 'evaluated_by', width: 120 },
      {
        title: 'Override',
        dataIndex: 'is_override',
        key: 'is_override',
        render: (v: boolean) => v ? <Tag color="warning">Override</Tag> : <Tag color="success">Auto</Tag>,
      },
    ]

    return (
      <Table
        columns={columns}
        dataSource={trace.rule_results}
        rowKey="id"
        pagination={{ pageSize: 20 }}
        size="middle"
      />
    )
  }

  const renderDocumentsTab = () => {
    // If we have trace with documents, show them
    if (trace?.documents.length) {
      const columns = [
        { title: 'Filename', dataIndex: 'original_filename', key: 'original_filename', width: 250 },
        { title: 'Type', dataIndex: 'document_type', key: 'document_type', width: 120 },
        { title: 'Subtype', dataIndex: 'document_subtype', key: 'document_subtype', width: 120 },
        { title: 'MIME', dataIndex: 'mime_type', key: 'mime_type', width: 120 },
        { title: 'Size', dataIndex: 'file_size_bytes', key: 'file_size_bytes', render: (v: number) => v ? `${(v / 1024).toFixed(1)} KB` : '-', width: 100 },
        { title: 'Status', dataIndex: 'processing_status', key: 'processing_status', render: (v: string) => <Tag>{v}</Tag>, width: 120 },
        { title: 'Received', dataIndex: 'received_at', key: 'received_at', render: (v: string) => new Date(v).toLocaleString(), width: 180 },
        { title: 'Sensitivity', dataIndex: 'sensitivity_level', key: 'sensitivity_level', render: (v: string) => <Tag color={v === 'HIGH' ? 'error' : v === 'MEDIUM' ? 'warning' : 'default'}>{v}</Tag>, width: 100 },
        {
          title: 'Actions',
          key: 'actions',
          width: 120,
          render: (_: any, record: ClaimDocument) => (
            <Space>
              <Button type="link" icon={<EyeOutlined />} size="small">View</Button>
              <Button type="link" icon={<DownloadOutlined />} size="small">Download</Button>
            </Space>
          ),
        },
      ]

      return (
        <div>
          <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 16 }}>
            <span>Total: {trace.documents.length} documents</span>
            <Button type="primary" icon={<UploadOutlined />} onClick={() => setDocUploadModal(true)}>
              Upload Document
            </Button>
          </div>
          <Table
            columns={columns}
            dataSource={trace.documents}
            rowKey="id"
            pagination={{ pageSize: 20 }}
            size="middle"
          />
        </div>
      )
    }

    // If we have a claim_id or policy_id but no documents, show upload option
    if (claimId || policyId) {
      return (
        <div style={{ textAlign: 'center', padding: 40 }}>
          <Alert message="No claim documents found" type="info" showIcon />
          <Button type="primary" icon={<UploadOutlined />} onClick={() => setDocUploadModal(true)} style={{ marginTop: 16 }}>
            Upload Document
          </Button>
        </div>
      )
    }

    // No search performed yet
    return (
      <div style={{ textAlign: 'center', padding: 40 }}>
        <Alert message="Search for a claim or policy to view documents" type="info" showIcon />
      </div>
    )
  }

  const renderEvidenceTab = () => {
    if (!trace?.evidence.length) {
      return (
        <div style={{ textAlign: 'center', padding: 40 }}>
          <Alert message="No extracted evidence found" type="info" showIcon />
        </div>
      )
    }

    const columns = [
      { title: 'Fact Type', dataIndex: 'fact_type', key: 'fact_type', width: 150 },
      { title: 'Subtype', dataIndex: 'fact_subtype', key: 'fact_subtype', width: 120 },
      {
        title: 'Fact Value',
        dataIndex: 'fact_value',
        key: 'fact_value',
        render: (val: any) => <pre style={{ fontSize: 11, maxHeight: 80, overflow: 'auto' }}>{formatJson(val)}</pre>,
      },
      { title: 'Display', dataIndex: 'fact_display', key: 'fact_display', width: 150 },
      { title: 'Doc', dataIndex: 'document_id', key: 'document_id', width: 100 },
      { title: 'Page', dataIndex: 'page_number', key: 'page_number', width: 80 },
      { title: 'Section', dataIndex: 'section_reference', key: 'section_reference', width: 100 },
      {
        title: 'Excerpt',
        dataIndex: 'excerpt_text',
        key: 'excerpt_text',
        render: (v: string) => v ? <Tooltip title={v}><Text ellipsis>{v}</Text></Tooltip> : '-',
        width: 250,
      },
      { title: 'Method', dataIndex: 'extraction_method', key: 'extraction_method', width: 120 },
      { title: 'Model', dataIndex: 'extraction_model', key: 'extraction_model', width: 120 },
      { title: 'Confidence', dataIndex: 'confidence_score', key: 'confidence_score', render: (v: number) => v ? `${(v * 100).toFixed(1)}%` : '-', width: 100 },
      { title: 'Verified', dataIndex: 'is_verified', key: 'is_verified', render: (v: boolean) => v ? <CheckCircleOutlined style={{ color: '#52c41a' }} /> : <CloseCircleOutlined style={{ color: '#ff4d4f' }} />, width: 80 },
      { title: 'Sensitivity', dataIndex: 'sensitivity_level', key: 'sensitivity_level', render: (v: string) => <Tag color={v === 'HIGH' ? 'error' : v === 'MEDIUM' ? 'warning' : 'default'}>{v}</Tag>, width: 100 },
    ]

    return (
      <Table
        columns={columns}
        dataSource={trace.evidence}
        rowKey="id"
        pagination={{ pageSize: 20 }}
        size="middle"
      />
    )
  }

  const renderComparisonsTab = () => {
    if (!trace?.comparisons.length) {
      return (
        <div style={{ textAlign: 'center', padding: 40 }}>
          <Alert message="No declaration vs evidence comparisons found" type="info" showIcon />
          <Button type="primary" icon={<CodeOutlined />} onClick={() => setComparisonModal({ open: true })} style={{ marginTop: 16 }}>
            Create Comparison
          </Button>
        </div>
      )
    }

    const columns = [
      { title: 'ID', dataIndex: 'id', key: 'id', width: 100 },
      { title: 'Declaration', dataIndex: 'declaration_id', key: 'declaration_id', render: (v: string) => {
        const d = trace.declarations.find(x => x.id === v)
        return d ? <Tooltip title={d.question_text}><Text ellipsis>{d.question_id}</Text></Tooltip> : v
      }, width: 150 },
      { title: 'Evidence', dataIndex: 'evidence_id', key: 'evidence_id', render: (v: string) => {
        const e = trace.evidence.find(x => x.id === v)
        return e ? <Tooltip title={e.fact_type}><Text ellipsis>{e.fact_type}</Text></Tooltip> : v
      }, width: 150 },
      {
        title: 'Result',
        dataIndex: 'comparison_result',
        key: 'comparison_result',
        render: (v: string) => <Tag color={comparisonResultColor(v)}>{v}</Tag>,
        width: 180,
      },
      { title: 'Confidence', dataIndex: 'confidence_score', key: 'confidence_score', render: (v: number) => v ? `${(v * 100).toFixed(1)}%` : '-', width: 100 },
      { title: 'Timing', dataIndex: 'timing_category', key: 'timing_category', width: 150 },
      { title: 'Reliability', dataIndex: 'evidence_reliability', key: 'evidence_reliability', render: (v: string) => v ? <Tag color={v === 'HIGH' ? 'success' : v === 'MEDIUM' ? 'warning' : v === 'LOW' ? 'error' : 'default'}>{v}</Tag> : '-', width: 100 },
      { title: 'Relevant', dataIndex: 'question_relevance', key: 'question_relevance', render: (v: boolean) => v ? 'Yes' : v === false ? 'No' : '-', width: 80 },
      { title: 'Impact', dataIndex: 'underwriting_impact', key: 'underwriting_impact', width: 150 },
      {
        title: 'Reviewer Status',
        dataIndex: 'reviewer_status',
        key: 'reviewer_status',
        render: (v: string) => v ? <Tag color={comparisonStatusColor(v)}>{v}</Tag> : '-',
        width: 120,
      },
      {
        title: 'Actions',
        key: 'actions',
        width: 120,
        render: (_: any, record: EvidenceComparison) => (
          <Space>
            <Button type="link" icon={<EditOutlined />} size="small" onClick={() => setComparisonModal({ open: true, declaration: trace.declarations.find(d => d.id === record.declaration_id), evidence: trace.evidence.find(e => e.id === record.evidence_id) })}>
              Review
            </Button>
          </Space>
        ),
      },
    ]

    return (
      <div>
        <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 16 }}>
          <span>Total: {trace.comparisons.length} comparisons</span>
          <Button type="primary" icon={<CodeOutlined />} onClick={() => setComparisonModal({ open: true })}>
            Create Comparison
          </Button>
        </div>
        <Table
          columns={columns}
          dataSource={trace.comparisons}
          rowKey="id"
          pagination={{ pageSize: 20 }}
          size="middle"
        />
      </div>
    )
  }

  const renderReviewCasesTab = () => {
    if (!trace?.review_cases.length) {
      return (
        <div style={{ textAlign: 'center', padding: 40 }}>
          <Alert message="No discrepancy review cases found" type="info" showIcon />
          <Button type="primary" icon={<SafetyOutlined />} onClick={() => setReviewCaseModal({ open: true })} style={{ marginTop: 16 }}>
            Create Review Case
          </Button>
        </div>
      )
    }

    const columns = [
      { title: 'Case #', dataIndex: 'case_number', key: 'case_number', width: 150 },
      { title: 'Title', dataIndex: 'title', key: 'title', width: 200 },
      { title: 'Status', dataIndex: 'status', key: 'status', render: (v: string) => <Tag color={reviewCaseStatusColor(v)}>{v}</Tag>, width: 120 },
      { title: 'Priority', dataIndex: 'priority', key: 'priority', render: (v: string) => <Tag color={priorityColor(v)}>{v}</Tag>, width: 100 },
      { title: 'Assigned To', dataIndex: 'assigned_to', key: 'assigned_to', width: 120 },
      {
        title: 'Materiality',
        dataIndex: 'materiality_conclusion',
        key: 'materiality_conclusion',
        render: (v: string) => v ? <Tag color={v === 'MATERIAL' ? 'error' : v === 'NOT_MATERIAL' ? 'success' : 'warning'}>{v}</Tag> : '-',
        width: 120,
      },
      { title: 'Recommendation', dataIndex: 'recommendation', key: 'recommendation', width: 150 },
      { title: 'Final Outcome', dataIndex: 'final_outcome', key: 'final_outcome', width: 120 },
      { title: 'Created', dataIndex: 'created_at', key: 'created_at', render: (v: string) => new Date(v).toLocaleString(), width: 180 },
      {
        title: 'Actions',
        key: 'actions',
        width: 100,
        render: (_: any, record: ClaimReviewCase) => (
          <Button type="link" icon={<EditOutlined />} size="small" onClick={() => setReviewCaseModal({ open: true, case: record })}>
            Edit
          </Button>
        ),
      },
    ]

    return (
      <div>
        <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 16 }}>
          <span>Total: {trace.review_cases.length} review cases</span>
          <Button type="primary" icon={<SafetyOutlined />} onClick={() => setReviewCaseModal({ open: true })}>
            Create Review Case
          </Button>
        </div>
        <Table
          columns={columns}
          dataSource={trace.review_cases}
          rowKey="id"
          pagination={{ pageSize: 20 }}
          size="middle"
        />
      </div>
    )
  }

  const renderAuditTab = () => {
    if (!trace) return <div />

    // Audit events would be loaded separately
    return (
      <div style={{ textAlign: 'center', padding: 40 }}>
        <Alert message="Audit trail loaded separately. Use the API endpoint /claims/{claim_id}/audit" type="info" showIcon />
      </div>
    )
  }

  const tabPanes = [
    { label: <span><DatabaseOutlined style={{ marginRight: 8 }} />Snapshot</span>, key: 'snapshot', children: renderSnapshotTab() },
    { label: <span><FileTextOutlined style={{ marginRight: 8 }} />Declarations</span>, key: 'declarations', children: renderDeclarationsTab() },
    { label: <span><CodeOutlined style={{ marginRight: 8 }} />Rule Results</span>, key: 'rule-results', children: renderRuleResultsTab() },
    { label: <span><PaperClipOutlined style={{ marginRight: 8 }} />Documents</span>, key: 'documents', children: renderDocumentsTab() },
    { label: <span><EyeOutlined style={{ marginRight: 8 }} />Evidence</span>, key: 'evidence', children: renderEvidenceTab() },
    { label: <span><CodeOutlined style={{ marginRight: 8 }} />Comparisons</span>, key: 'comparisons', children: renderComparisonsTab() },
    { label: <span><SafetyOutlined style={{ marginRight: 8 }} />Review Cases</span>, key: 'review-cases', children: renderReviewCasesTab() },
    { label: <span><ClockCircleOutlined style={{ marginRight: 8 }} />Audit Trail</span>, key: 'audit', children: renderAuditTab() },
  ]

  return (
    <div style={{ padding: 24, background: 'var(--slate-950)', minHeight: '100vh' }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 24 }}>
        <Title level={3} style={{ color: 'var(--slate-100)' }}>Claims Workspace</Title>
        <div style={{ display: 'flex', gap: 12, alignItems: 'center', flexWrap: 'wrap' }}>
          <Radio.Group value={searchMode} onChange={(e) => handleModeChange(e.target.value as 'claimId' | 'policyNumber')} style={{ marginRight: 16 }}>
            <Radio.Button value="claimId">Claim ID (UUID)</Radio.Button>
            <Radio.Button value="policyNumber">Policy Number</Radio.Button>
          </Radio.Group>
          <Input
            placeholder={searchMode === 'claimId' ? 'Enter Claim ID (UUID)' : 'Enter Policy Number (e.g., RUW-26-000002)'}
            value={searchValue}
            onChange={e => setSearchValue(e.target.value)}
            onPressEnter={handleSearch}
            style={{ width: 300 }}
            allowClear
          />
          <Button type="primary" icon={<SearchOutlined />} loading={loading} onClick={handleSearch}>
            Load Trace
          </Button>
          <Button icon={<ReloadOutlined />} onClick={loadTrace} disabled={loading}>
            Refresh
          </Button>
        </div>
      </div>

      {searchValue && !trace && !loading && (
        <Alert message={searchMode === 'claimId' ? 'No trace data found for this claim ID' : 'No trace data found for this policy number'} type="warning" showIcon />
      )}

      {(trace || claimId || policyId) && (
        <Tabs
          activeKey={activeTab}
          onChange={setActiveTab}
          items={tabPanes}
          tabBarExtraContent={
            trace && (
              <Space>
                <Badge count={trace.declarations.length} color="blue" style={{ marginRight: 8 }}>
                  <FileTextOutlined /> Declarations
                </Badge>
                <Badge count={trace.rule_results.length} color="purple" style={{ marginRight: 8 }}>
                  <CodeOutlined /> Rules
                </Badge>
                <Badge count={trace.documents.length} color="orange" style={{ marginRight: 8 }}>
                  <PaperClipOutlined /> Docs
                </Badge>
                <Badge count={trace.evidence.length} color="cyan" style={{ marginRight: 8 }}>
                  <EyeOutlined /> Evidence
                </Badge>
                <Badge count={trace.comparisons.length} color="gold" style={{ marginRight: 8 }}>
                  <CodeOutlined /> Comparisons
                </Badge>
                <Badge count={trace.review_cases.length} color="red" style={{ marginRight: 8 }}>
                  <SafetyOutlined /> Reviews
                </Badge>
              </Space>
            )
          }
        />
      )}
    </div>
  )
}