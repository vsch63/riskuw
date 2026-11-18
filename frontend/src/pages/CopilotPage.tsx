import { useEffect, useState, useCallback, useMemo } from 'react'
import { Select, Spin, Empty, Divider, Input, Tooltip } from 'antd'
import { RobotOutlined, SearchOutlined } from '@ant-design/icons'
import { workbenchAPI as wbApi } from '../api/client'
import CopilotPanel from '../components/CopilotPanel'

const { Option } = Select

interface QueueCase {
  case_ref_id: number
  case_uuid?: string
  applicant_ref: string
  applicant_name?: string
  product_code: string
  face_amount: number
  age: number
  gender: string
  outcome: string
  risk_class: string
  net_debit_points: number
  reason: string
  decision_date: string
  assignment_id?: number
  assigned_to?: string
  workbench_status: string
  priority: string
  sla_due_at?: string
  sla_breached: boolean
  final_outcome?: string
  note_count: number
  pending_requirements: number
}

export default function CopilotPage() {
  const [cases, setCases] = useState<QueueCase[]>([])
  const [loading, setLoading] = useState(true)
  const [selectedCase, setSelectedCase] = useState<QueueCase | null>(null)
  const [tenantId, setTenantId] = useState('')
  const [searchTerm, setSearchTerm] = useState('')
  const [searchLoading, setSearchLoading] = useState(false)

  // Load cases on mount
  useEffect(() => {
    loadCases()
  }, [])

  const loadCases = useCallback(async (search = '') => {
    setSearchLoading(true)
    try {
      const params = new URLSearchParams({
        status: 'ALL',
        assigned_to: 'ALL',
        priority: 'ALL',
      })
      if (search) params.append('search', search)
      const response = await wbApi.get(`/workbench/queue?${params.toString()}`)
      if (response?.cases) {
        setCases(response.cases)
      }
      // Get tenant ID from auth store or localStorage
      const userStr = localStorage.getItem('riskuw_user')
      if (userStr) {
        try {
          const user = JSON.parse(userStr)
          setTenantId(user.tenant_id || '')
        } catch {}
      }
    } catch (error) {
      console.error('Failed to load cases:', error)
    } finally {
      setLoading(false)
      setSearchLoading(false)
    }
  }, [])

  // Debounced search
  useEffect(() => {
    const timer = setTimeout(() => {
      loadCases(searchTerm)
    }, 300)
    return () => clearTimeout(timer)
  }, [searchTerm, loadCases])

  const handleCaseChange = (value: string) => {
    if (!value) {
      setSelectedCase(null)
      return
    }
    const found = cases.find(c => String(c.case_ref_id) === value)
    setSelectedCase(found || null)
  }

  const getCopilotCaseId = (c: QueueCase): string => {
    // Prefer UUID from uw_case (case_uuid), fallback to integer case_ref_id
    return c.case_uuid || String(c.case_ref_id)
  }

  const caseOptions = useMemo(() => cases.map(c => (
    <Option key={c.case_ref_id} value={String(c.case_ref_id)}>
      {c.applicant_name || c.applicant_ref} — {c.product_code} — ₹{c.face_amount.toLocaleString('en-IN')} — {c.workbench_status}
    </Option>
  )), [cases])

  return (
    <div style={{ padding: '32px 36px', height: '100%', display: 'flex', flexDirection: 'column' }}>
      <div style={{ marginBottom: 24 }}>
        <h1 style={{ fontWeight: 700, fontSize: 22, color: 'var(--slate-200)', margin: 0, letterSpacing: '-0.02em', display: 'flex', alignItems: 'center', gap: 10 }}>
          <RobotOutlined style={{ color: 'var(--teal-400)' }} />
          AI Copilot
        </h1>
        <p style={{ color: '#6b7280', fontSize: 13, marginTop: 4, marginBottom: 0 }}>
          Generate case summaries, explain decisions, and query underwriting guidelines.
        </p>
      </div>

      {/* Case Selector */}
      <div style={{ marginBottom: 24, background: 'var(--navy-800)', border: '1px solid var(--alpha-06)', borderRadius: 10, padding: '20px 24px' }}>
        <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 12, flexWrap: 'wrap' }}>
            <div style={{ flex: 1, minWidth: 280, position: 'relative' }}>
              <Input.Search
                placeholder="Search by policy #, applicant name, case ID…"
                value={searchTerm}
                onChange={e => setSearchTerm(e.target.value)}
                onSearch={value => setSearchTerm(value)}
                enterButton
                size="large"
                style={{ width: '100%' }}
                loading={searchLoading}
              />
              {searchTerm && (
                <Tooltip title="Clear search">
                  <span style={{ position: 'absolute', right: 44, top: '50%', transform: 'translateY(-50%)', cursor: 'pointer', color: 'var(--slate-500)', fontSize: 16 }} onClick={() => setSearchTerm('')}>
                    ✕
                  </span>
                </Tooltip>
              )}
            </div>
            {cases.length > 0 && (
              <span style={{ color: 'var(--slate-500)', fontSize: 12, whiteSpace: 'nowrap' }}>
                {cases.length} case{cases.length !== 1 ? 's' : ''} found
              </span>
            )}
          </div>
          <div style={{ display: 'flex', alignItems: 'center', gap: 16, flexWrap: 'wrap' }}>
            <div style={{ flex: 1, minWidth: 280 }}>
              <Select
                placeholder="Select a case to analyze…"
                value={selectedCase ? String(selectedCase.case_ref_id) : undefined}
                onChange={handleCaseChange}
                style={{ width: '100%' }}
                size="large"
                showSearch
                filterOption={(input, option) =>
                  (option.props.children as string).toLowerCase().includes(input.toLowerCase())
                }
              >
                {caseOptions}
              </Select>
            </div>
            {selectedCase && (
              <div style={{ display: 'flex', gap: 12, alignItems: 'center', color: 'var(--slate-400)', fontSize: 12 }}>
                <span>Priority: <strong style={{ color: 'var(--slate-200)' }}>{selectedCase.priority}</strong></span>
                <span>Status: <strong style={{ color: 'var(--slate-200)' }}>{selectedCase.workbench_status}</strong></span>
                <span>SAR: <strong style={{ color: 'var(--slate-200)' }}>{selectedCase.face_amount.toLocaleString('en-IN')}</strong></span>
              </div>
            )}
          </div>
        </div>
      </div>

      <Divider style={{ marginBottom: 24 }} />

      {/* Copilot Panel */}
      <div style={{ flex: 1, display: 'flex', flexDirection: 'column', minHeight: 0 }}>
        {loading ? (
          <div style={{ flex: 1, display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
            <Spin size="large" />
          </div>
        ) : cases.length === 0 ? (
          <div style={{ flex: 1, display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center', gap: 16, color: 'var(--slate-500)' }}>
            <RobotOutlined style={{ fontSize: 48, opacity: 0.3 }} />
            <div>No referred cases found</div>
            <div style={{ fontSize: 12 }}>Cases with "REFERRED" outcome will appear here</div>
          </div>
        ) : !selectedCase ? (
          <div style={{ flex: 1, display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center', gap: 16, color: 'var(--slate-500)' }}>
            <RobotOutlined style={{ fontSize: 48, opacity: 0.3 }} />
            <div>Select a case to open the AI Copilot</div>
            <div style={{ fontSize: 12, maxWidth: 400, textAlign: 'center' }}>
              Choose a case from the dropdown above to generate summaries, explain decisions, or ask guideline questions.
            </div>
          </div>
        ) : (
          <CopilotPanel
            caseId={getCopilotCaseId(selectedCase)}
            tenantId={tenantId}
            onClose={() => setSelectedCase(null)}
          />
        )}
      </div>
    </div>
  )
}