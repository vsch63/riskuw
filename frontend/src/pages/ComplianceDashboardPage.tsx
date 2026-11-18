import { useEffect, useState } from 'react'
import { Spin, Statistic, Row, Col, Card, Tag, Table, Tabs, Tooltip, Divider, Alert, Button, Space } from 'antd'
import {
  SafetyOutlined, CheckCircleOutlined, CloseCircleOutlined, ExclamationCircleOutlined,
  ClockCircleOutlined, FileTextOutlined, DatabaseOutlined, SecurityScanOutlined,
  DownloadOutlined, SettingOutlined, SyncOutlined, WarningOutlined,
} from '@ant-design/icons'
import { complianceAPI } from '../api/client'
import { useNavigate } from 'react-router-dom'

// ── Types ──────────────────────────────────────────────────────────────────────
interface ConsentPurpose {
  id: string; code: string; name: string; description?: string;
  legal_basis: string; is_required: boolean; display_order: number;
  is_active: boolean; created_at: string; updated_at: string;
}
interface ConsentRequest {
  id: string; tenant_id: string; applicant_ref: string; purpose_code: string;
  status: string; consent_version: string; method: string;
  granted_at?: string; withdrawn_at?: string; expires_at?: string;
  created_at: string; updated_at: string;
}
interface ApplicantConsentSummary {
  applicant_ref: string; tenant_id: string;
  purposes: Array<{
    purpose_code: string; purpose_name: string; legal_basis: string; is_required: boolean;
    status: string; consent_version?: string; granted_at?: string;
    withdrawn_at?: string; expires_at?: string;
  }>;
  has_required_consent: boolean; missing_required: string[];
  policy_version?: string; updated_at: string;
}
interface ConsentLogEntry {
  id: string; consent_request_id: string; tenant_id: string;
  applicant_ref: string; purpose_code: string;
  previous_status?: string; new_status: string;
  changed_by: string; change_reason?: string; change_method?: string;
  created_at: string;
}
interface ErasureRequest {
  id: string; tenant_id: string; applicant_ref: string; status: string;
  legal_basis: string; requested_by: string; reason?: string;
  verified_at?: string; executed_at?: string; created_at: string;
}
interface RetentionStatus {
  total_tables: number; processed_tables: number; pending_tables: number;
  last_run?: string; next_run?: string; errors: number;
}
interface RetentionPolicy {
  table_name: string; policy_type: string; retention_years: number;
  is_active: boolean; description?: string;
}
interface AuditEvent {
  id: string; tenant_id: string; actor_id?: string; actor_role?: string;
  action: string; resource_type: string; resource_id?: string;
  changes?: Record<string, any>; metadata?: Record<string, any>;
  ip_address?: string; user_agent?: string; created_at: string;
}

const STATUS_COLOR: Record<string, string> = {
  GRANTED: '#22c55e', WITHDRAWN: '#ef4444', EXPIRED: '#fbbf24',
  PENDING: '#60a5fa', NOT_GRANTED: '#94a3b8',
}
const ERASURE_STATUS_COLOR: Record<string, string> = {
  PENDING: '#60a5fa', VERIFIED: '#fbbf24', EXECUTING: '#c084fc',
  COMPLETED: '#22c55e', REJECTED: '#ef4444', FAILED: '#ef4444',
}

// ── Helper ─────────────────────────────────────────────────────────────────────
function timeAgo(iso?: string): string {
  if (!iso) return '—'
  const ms = Date.now() - new Date(iso).getTime()
  if (ms < 0) return 'future'
  const m = Math.floor(ms / 60000)
  if (m < 1) return 'now'
  if (m < 60) return `${m}m ago`
  const h = Math.floor(m / 60)
  if (h < 24) return `${h}h ago`
  return `${Math.floor(h / 24)}d ago`
}

function StatusTag({ status, colorMap = STATUS_COLOR }: { status: string; colorMap?: Record<string, string> }) {
  return (
    <Tag color={colorMap[status] ?? 'default'} style={{ fontSize: 11, fontFamily: 'var(--font-mono)', fontWeight: 600 }}>
      {status}
    </Tag>
  )
}

// ── Metric Card ────────────────────────────────────────────────────────────────
function MetricCard({ label, value, icon, color, subLabel, trend }: {
  label: string; value: string | number; icon: React.ReactNode; color: string;
  subLabel?: string; trend?: number | null;
}) {
  const trendEl = trend == null ? null : trend > 0 ? (
    <span style={{ color: '#22c55e', fontSize: 10, fontFamily: 'var(--font-mono)', fontWeight: 700 }}>▲ {trend.toFixed(1)}%</span>
  ) : trend < 0 ? (
    <span style={{ color: '#ef4444', fontSize: 10, fontFamily: 'var(--font-mono)', fontWeight: 700 }}>▼ {Math.abs(trend).toFixed(1)}%</span>
  ) : (
    <span style={{ color: 'var(--slate-500)', fontSize: 10, fontFamily: 'var(--font-mono)' }}>0.0%</span>
  )
  return (
    <div className="risk-card" style={{
      background: 'var(--alpha-03)', border: '1px solid var(--alpha-08)',
      borderRadius: 14, padding: '18px 20px', display: 'flex', alignItems: 'center', gap: 14,
    }}>
      <div style={{
        width: 42, height: 42, borderRadius: 11,
        background: `${color}18`, border: `1.5px solid ${color}30`,
        display: 'flex', alignItems: 'center', justifyContent: 'center',
        fontSize: 18, color, flexShrink: 0,
      }}>
        {icon}
      </div>
      <div style={{ flex: 1, minWidth: 0 }}>
        <div style={{ display: 'flex', alignItems: 'baseline', gap: 8 }}>
          <span style={{
            fontFamily: 'var(--font-mono)', fontSize: 24, fontWeight: 700,
            color: 'var(--white)', lineHeight: 1,
          }}>{value}</span>
          {trendEl}
        </div>
        <div style={{ fontSize: 11, color: 'var(--slate-500)', marginTop: 4 }}>{label}</div>
        {subLabel && <div style={{ fontSize: 10, color: 'var(--slate-600)', marginTop: 2 }}>{subLabel}</div>}
      </div>
    </div>
  )
}

// ── Main Page ──────────────────────────────────────────────────────────────────
export default function ComplianceDashboardPage() {
  const navigate = useNavigate()
  const [loading, setLoading] = useState(true)
  const [refreshKey, setRefreshKey] = useState(0)

  // Consent
  const [purposes, setPurposes] = useState<ConsentPurpose[]>([])
  const [consentRequests, setConsentRequests] = useState<ConsentRequest[]>([])
  const [consentLog, setConsentLog] = useState<ConsentLogEntry[]>([])
  const [activePolicy, setActivePolicy] = useState<any>(null)
  const [complianceConfig, setComplianceConfig] = useState<{ consent_required: boolean; consent_version: string }>({ consent_required: false, consent_version: '1.0' })

  // Erasure
  const [erasureRequests, setErasureRequests] = useState<ErasureRequest[]>([])
  const [piiFields, setPiiFields] = useState<any[]>([])

  // Retention
  const [retentionStatus, setRetentionStatus] = useState<RetentionStatus | null>(null)
  const [retentionPolicies, setRetentionPolicies] = useState<RetentionPolicy[]>([])
  const [retentionOverrides, setRetentionOverrides] = useState<any[]>([])

  // Audit
  const [auditEvents, setAuditEvents] = useState<AuditEvent[]>([])

  // Errors
  const [errors, setErrors] = useState<Record<string, string>>({})

  async function loadAll() {
    setLoading(true)
    setErrors({})
    try {
      await Promise.allSettled([
        complianceAPI.listPurposes().then(r => setPurposes(r.data?.purposes ?? r.data ?? [])).catch(e => setErrors({...errors, purposes: e.message})),
        complianceAPI.getConsentRequests({ limit: 50 }).then(r => setConsentRequests(r.data?.requests ?? r.data ?? [])).catch(e => setErrors({...errors, consentRequests: e.message})),
        complianceAPI.getConsentLog({ limit: 50 }).then(r => setConsentLog(r.data?.logs ?? r.data ?? [])).catch(e => setErrors({...errors, consentLog: e.message})),
        complianceAPI.getActivePolicyVersion().then(r => setActivePolicy(r.data?.policy ?? r.data)).catch(() => {}),
        complianceAPI.getComplianceConfig().then(r => setComplianceConfig(r.data?.config ?? r.data)).catch(() => {}),

        complianceAPI.listErasureRequests({ limit: 20 }).then(r => setErasureRequests(r.data?.requests ?? r.data ?? [])).catch(e => setErrors({...errors, erasure: e.message})),
        complianceAPI.listPIIFields().then(r => setPiiFields(r.data?.fields ?? r.data ?? [])).catch(() => {}),

        complianceAPI.getRetentionStatus().then(r => setRetentionStatus(r.data?.status ?? r.data)).catch(e => setErrors({...errors, retention: e.message})),
        complianceAPI.listRetentionPolicies().then(r => setRetentionPolicies(r.data?.policies ?? r.data ?? [])).catch(() => {}),
        complianceAPI.listRetentionOverrides().then(r => setRetentionOverrides(r.data?.overrides ?? r.data ?? [])).catch(() => {}),

        // Audit events - map backend fields to frontend format
        complianceAPI.listAuditEvents({ limit: 30 }).then(r => {
          const raw = Array.isArray(r.data) ? r.data : (r.data?.events ?? r.data?.items ?? []);
          const mapped = raw.map((e: any) => ({
            id: e.event_id,
            created_at: e.occurred_at,
            action: e.event_type,
            resource_type: e.entity_type,
            resource_id: e.entity_id,
            actor_id: e.actor_username,
            actor_role: e.actor_role,
            outcome: e.outcome,
            failure_reason: e.failure_reason,
            changes: e.after_state ? Object.keys(e.after_state) : [],
            ip_address: e.actor_ip,
            metadata: e.event_metadata,
          }));
          setAuditEvents(mapped);
        }).catch(e => setErrors({...errors, audit: e.message})),
      ])
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => { loadAll() }, [refreshKey])

  const refresh = () => setRefreshKey(k => k + 1)

  // ── Derived metrics ──────────────────────────────────────────────────────────
  const requiredPurposes = purposes.filter(p => p.is_required && p.is_active).length
  const optionalPurposes = purposes.filter(p => !p.is_required && p.is_active).length
  const grantedConsents = consentRequests.filter(r => r.status === 'GRANTED').length
  const withdrawnConsents = consentRequests.filter(r => r.status === 'WITHDRAWN').length
  const pendingErasures = erasureRequests.filter(r => ['PENDING', 'VERIFIED', 'EXECUTING'].includes(r.status)).length
  const completedErasures = erasureRequests.filter(r => r.status === 'COMPLETED').length

  if (loading) {
    return (
      <div style={{ padding: '32px 36px', maxWidth: 1100 }}>
        <div style={{ display: 'flex', justifyContent: 'center', paddingTop: 80 }}>
          <Spin size="large" />
        </div>
      </div>
    )
  }

  return (
    <div style={{ padding: '32px 36px', maxWidth: 1300 }}>
      {/* Header */}
      <div style={{ marginBottom: 28, display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', flexWrap: 'wrap', gap: 16 }}>
        <div>
          <h1 style={{
            fontFamily: 'var(--font-display)', fontWeight: 700, fontSize: 22,
            color: 'var(--white)', margin: 0, letterSpacing: '-0.02em',
          }}>
            DPDP / IRDAI Compliance Dashboard
          </h1>
          <p style={{ color: 'var(--slate-500)', fontSize: 13, marginTop: 4, marginBottom: 0 }}>
            Consent management · Erasure requests · Retention policies · Audit trail · SIEM export
          </p>
        </div>
        <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap' }}>
          <Button onClick={refresh} icon={<SyncOutlined />} style={{ background: 'var(--alpha-04)', borderColor: 'var(--alpha-08)' }}>Refresh</Button>
          <Button onClick={() => navigate('/system-config')} icon={<SettingOutlined />} style={{ background: 'rgba(0,212,170,0.1)', borderColor: 'rgba(0,212,170,0.3)' }}>Configure</Button>
          <Tooltip title="Download SIEM export (JSON)">
            <Button onClick={() => complianceAPI.exportSIEM('json').then(r => { const blob = new Blob([JSON.stringify(r.data, null, 2)], { type: 'application/json' }); const url = URL.createObjectURL(blob); const a = document.createElement('a'); a.href = url; a.download = `siem-export-${Date.now()}.json`; a.click(); URL.revokeObjectURL(url); })} icon={<DownloadOutlined />} style={{ background: 'var(--alpha-04)', borderColor: 'var(--alpha-08)' }} />
          </Tooltip>
        </div>
      </div>

      {/* Errors banner */}
      {Object.keys(errors).length > 0 && (
        <Alert
          message="Some data failed to load"
          description={Object.entries(errors).map(([k, v]) => `${k}: ${v}`).join('; ')}
          type="warning"
          showIcon
          style={{ marginBottom: 24, background: 'rgba(251,191,36,0.1)', borderColor: 'rgba(251,191,36,0.3)', color: '#fbbf24' }}
        />
      )}

      {/* Key Metrics Row */}
      <Row gutter={[16, 16]} style={{ marginBottom: 28 }}>
        <Col xs={24} sm={12} md={6} lg={4}>
          <MetricCard label="Consent Purposes (Required)" value={requiredPurposes} icon={<SecurityScanOutlined />} color="#c084fc" subLabel={`${optionalPurposes} optional`} />
        </Col>
        <Col xs={24} sm={12} md={6} lg={4}>
          <MetricCard label="Active Consents" value={grantedConsents} icon={<CheckCircleOutlined />} color="#22c55e" subLabel={`${withdrawnConsents} withdrawn`} />
        </Col>
        <Col xs={24} sm={12} md={6} lg={4}>
          <MetricCard label="Erasure Requests" value={pendingErasures} icon={<SafetyOutlined />} color="#fbbf24" subLabel={`${completedErasures} completed`} />
        </Col>
        <Col xs={24} sm={12} md={6} lg={4}>
          <MetricCard label="Retention Policies" value={retentionPolicies.length} icon={<DatabaseOutlined />} color="#00d4aa" subLabel={retentionStatus ? `${retentionStatus.pending_tables} pending` : '—'} />
        </Col>
        <Col xs={24} sm={12} md={6} lg={4}>
          <MetricCard label="Compliance Config" value={complianceConfig.consent_required ? 'ENFORCED' : 'OPTIONAL'} icon={complianceConfig.consent_required ? <CheckCircleOutlined /> : <ClockCircleOutlined />} color={complianceConfig.consent_required ? '#22c55e' : '#fbbf24'} subLabel={`v${complianceConfig.consent_version}`} />
        </Col>
        <Col xs={24} sm={12} md={6} lg={4}>
          <MetricCard label="Audit Events (30d)" value={auditEvents.length} icon={<FileTextOutlined />} color="#60a5fa" subLabel="Recent activity" />
        </Col>
      </Row>

      {/* Tabs for detailed sections */}
      <Tabs defaultActiveKey="consent" items={[
        { key: 'consent', label: 'Consent Management', icon: <SecurityScanOutlined /> },
        { key: 'erasure', label: 'Erasure Requests', icon: <SafetyOutlined /> },
        { key: 'retention', label: 'Retention Policies', icon: <DatabaseOutlined /> },
        { key: 'audit', label: 'Audit Trail & SIEM', icon: <FileTextOutlined /> },
      ]} style={{ background: 'var(--navy-900)', border: '1px solid var(--alpha-06)', borderRadius: 14, overflow: 'hidden' }}>
        {/* Consent Tab */}
        <Tabs.TabPane key="consent" tab="Consent Management">
          <div style={{ padding: 24 }}>
            <Row gutter={[16, 16]} style={{ marginBottom: 24 }}>
              <Col xs={24} md={12}>
                <Card title="Purpose Registry" style={{ background: 'var(--navy-800)', border: '1px solid var(--alpha-06)', height: '100%' }}>
                  <Table
                    size="small"
                    dataSource={purposes.filter(p => p.is_active).sort((a, b) => a.display_order - b.display_order)}
                    rowKey="code"
                    pagination={false}
                    columns={[
                      { title: 'Code', dataIndex: 'code', key: 'code', width: 140, render: (v: string) => <span style={{ fontFamily: 'var(--font-mono)', fontSize: 11, fontWeight: 600 }}>{v}</span> },
                      { title: 'Name', dataIndex: 'name', key: 'name', width: 200 },
                      { title: 'Legal Basis', dataIndex: 'legal_basis', key: 'legal_basis', width: 140, render: (v: string) => <Tag color={v.includes('CONSENT') ? 'cyan' : v.includes('CONTRACT') ? 'blue' : v.includes('OBLIGATION') ? 'purple' : v.includes('INTEREST') ? 'green' : 'default'} style={{ fontSize: 10, fontFamily: 'var(--font-mono)' }}>{v}</Tag> },
                      { title: 'Required', dataIndex: 'is_required', key: 'is_required', width: 80, align: 'center', render: (v: boolean) => v ? <Tag color="red" style={{ fontSize: 10 }}>YES</Tag> : <Tag style={{ fontSize: 10 }}>NO</Tag> },
                    ]}
                  />
                </Card>
              </Col>
              <Col xs={24} md={12}>
                <Card title="Compliance Configuration" style={{ background: 'var(--navy-800)', border: '1px solid var(--alpha-06)', height: '100%' }}>
                  <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
                    <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', padding: '16px', background: 'var(--alpha-03)', borderRadius: 10, border: `1px solid ${complianceConfig.consent_required ? '#22c55e30' : '#fbbf2430'}` }}>
                      <div>
                        <div style={{ fontSize: 11, color: 'var(--slate-500)', marginBottom: 4 }}>Consent Enforcement</div>
                        <div style={{ fontFamily: 'var(--font-display)', fontSize: 18, fontWeight: 700, color: complianceConfig.consent_required ? '#22c55e' : '#fbbf24' }}>
                          {complianceConfig.consent_required ? 'ENFORCED' : 'OPTIONAL'}
                        </div>
                      </div>
                      <Tag color={complianceConfig.consent_required ? 'success' : 'warning'} style={{ fontSize: 11 }}>
                        {complianceConfig.consent_required ? <CheckCircleOutlined /> : <ClockCircleOutlined />} {complianceConfig.consent_required ? 'Active' : 'Passive'}
                      </Tag>
                    </div>
                    <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', padding: '12px 16px', background: 'var(--alpha-03)', borderRadius: 10 }}>
                      <div>
                        <div style={{ fontSize: 11, color: 'var(--slate-500)', marginBottom: 4 }}>Policy Version</div>
                        <div style={{ fontFamily: 'var(--font-mono)', fontSize: 14, fontWeight: 600, color: 'var(--white)' }}>{complianceConfig.consent_version}</div>
                      </div>
                      <div style={{ textAlign: 'right' }}>
                        <div style={{ fontSize: 11, color: 'var(--slate-500)', marginBottom: 4 }}>Active Policy</div>
                        <div style={{ fontFamily: 'var(--font-mono)', fontSize: 12, color: activePolicy ? '#00d4aa' : '#ef4444' }}>
                          {activePolicy ? `${activePolicy.version} (${activePolicy.title})` : 'None configured'}
                        </div>
                      </div>
                    </div>
                    <div style={{ fontSize: 11, color: 'var(--slate-500)', lineHeight: 1.6, paddingTop: 8 }}>
                      <strong>DPDP Sec 6 / GDPR Art 7:</strong> When enforced, all required purposes (Underwriting, Claims, Regulatory) must have GRANTED consent before processing. Optional purposes (Marketing, Analytics, Third-Party, Profiling) require explicit applicant consent.
                    </div>
                  </div>
                </Card>
              </Col>
            </Row>

            <Divider style={{ marginBottom: 16 }} />

            <Row gutter={[16, 16]}>
              <Col xs={24} md={8}>
                <Card title="Recent Consent Requests" style={{ background: 'var(--navy-800)', border: '1px solid var(--alpha-06)', height: '100%' }}>
                  <Table
                    size="small"
                    dataSource={consentRequests.slice(0, 20)}
                    rowKey="id"
                    pagination={false}
                    columns={[
                      { title: 'Applicant', dataIndex: 'applicant_ref', key: 'applicant_ref', width: 120, render: (v: string) => <span style={{ fontFamily: 'var(--font-mono)', fontSize: 11 }}>{v}</span> },
                      { title: 'Purpose', dataIndex: 'purpose_code', key: 'purpose_code', width: 120, render: (v: string) => <span style={{ fontFamily: 'var(--font-mono)', fontSize: 11, fontWeight: 600 }}>{v}</span> },
                      { title: 'Status', dataIndex: 'status', key: 'status', width: 100, render: (v: string) => <StatusTag status={v} /> },
                      { title: 'Version', dataIndex: 'consent_version', key: 'consent_version', width: 80, render: (v: string) => <span style={{ fontFamily: 'var(--font-mono)', fontSize: 10, color: 'var(--slate-400)' }}>{v}</span> },
                      { title: 'Method', dataIndex: 'method', key: 'method', width: 90, render: (v: string) => <Tag style={{ fontSize: 10 }}>{v}</Tag> },
                      { title: 'Granted', dataIndex: 'granted_at', key: 'granted_at', width: 120, render: (v: string) => v ? timeAgo(v) : '—' },
                    ]}
                  />
                </Card>
              </Col>
              <Col xs={24} md={8}>
                <Card title="Consent Audit Log (Recent)" style={{ background: 'var(--navy-800)', border: '1px solid var(--alpha-06)', height: '100%' }}>
                  <Table
                    size="small"
                    dataSource={consentLog.slice(0, 20)}
                    rowKey="id"
                    pagination={false}
                    columns={[
                      { title: 'Time', dataIndex: 'created_at', key: 'created_at', width: 100, render: (v: string) => timeAgo(v) },
                      { title: 'Applicant', dataIndex: 'applicant_ref', key: 'applicant_ref', width: 100, render: (v: string) => <span style={{ fontFamily: 'var(--font-mono)', fontSize: 11 }}>{v}</span> },
                      { title: 'Purpose', dataIndex: 'purpose_code', key: 'purpose_code', width: 100, render: (v: string) => <span style={{ fontFamily: 'var(--font-mono)', fontSize: 11, fontWeight: 600 }}>{v}</span> },
                      { title: 'Change', dataIndex: 'new_status', key: 'new_status', width: 140, render: (_, record: ConsentLogEntry) => (
                        <span style={{ fontSize: 11, fontFamily: 'var(--font-mono)' }}>
                          {record.previous_status ? `${record.previous_status} → ` : ''}
                          <strong style={{ color: STATUS_COLOR[record.new_status] ?? 'var(--white)' }}>{record.new_status}</strong>
                        </span>
                      )},
                      { title: 'By', dataIndex: 'changed_by', key: 'changed_by', width: 100, render: (v: string) => <span style={{ fontSize: 11, color: 'var(--slate-400)' }}>{v}</span> },
                    ]}
                  />
                </Card>
              </Col>
              <Col xs={24} md={8}>
                <Card title="Consent Summary (Sample)" style={{ background: 'var(--navy-800)', border: '1px solid var(--alpha-06)', height: '100%' }}>
                  {consentRequests.length > 0 ? (
                    <>
                      {(() => {
                        const applicants = [...new Set(consentRequests.map(r => r.applicant_ref))].slice(0, 3)
                        return applicants.map(appRef => {
                          const reqs = consentRequests.filter(r => r.applicant_ref === appRef)
                          const required = purposes.filter(p => p.is_required).map(p => p.code)
                          const granted = reqs.filter(r => r.status === 'GRANTED').map(r => r.purpose_code)
                          const missing = required.filter(p => !granted.includes(p))
                          return (
                            <div key={appRef} style={{ marginBottom: 16, padding: 12, background: 'var(--alpha-03)', borderRadius: 8, border: '1px solid var(--alpha-06)' }}>
                              <div style={{ fontWeight: 600, fontFamily: 'var(--font-mono)', fontSize: 12, marginBottom: 8, color: 'var(--white)' }}>{appRef}</div>
                              <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
                                {purposes.filter(p => p.is_active).map(p => (
                                  <Tooltip key={p.code} title={`${p.name} (${p.legal_basis})`}>
                                    <Tag
                                      color={granted.includes(p.code) ? 'success' : missing.includes(p.code) ? 'error' : 'default'}
                                      style={{ fontSize: 10, fontFamily: 'var(--font-mono)', fontWeight: 600 }}
                                    >
                                      {p.code}
                                    </Tag>
                                  </Tooltip>
                                ))}
                              </div>
                              <div style={{ fontSize: 10, color: 'var(--slate-500)', marginTop: 6 }}>
                                Required: {required.filter(p => granted.includes(p)).length}/{required.length} • {missing.length > 0 && <span style={{ color: '#ef4444' }}>Missing: {missing.join(', ')}</span>}
                              </div>
                            </div>
                          )
                        })
                      })()}
                    </>
                  ) : (
                    <div style={{ textAlign: 'center', color: 'var(--slate-500)', padding: 32 }}>
                      No consent requests found. Grant consent via API or applicant portal.
                    </div>
                  )}
                </Card>
              </Col>
            </Row>
          </div>
        </Tabs.TabPane>

        {/* Erasure Tab */}
        <Tabs.TabPane key="erasure" tab="Erasure Requests">
          <div style={{ padding: 24 }}>
            <Row gutter={[16, 16]} style={{ marginBottom: 24 }}>
              <Col xs={24} md={8}>
                <Card title="PII Field Registry" style={{ background: 'var(--navy-800)', border: '1px solid var(--alpha-06)', height: '100%' }}>
                  <div style={{ fontSize: 11, color: 'var(--slate-500)', marginBottom: 12 }}>
                    {piiFields.length} tables with PII fields defined
                  </div>
                  <Table
                    size="small"
                    dataSource={piiFields.slice(0, 15)}
                    rowKey="table_name"
                    pagination={false}
                    columns={[
                      { title: 'Table', dataIndex: 'table_name', key: 'table_name', width: 180, render: (v: string) => <span style={{ fontFamily: 'var(--font-mono)', fontSize: 11 }}>{v}</span> },
                      { title: 'Fields', dataIndex: 'fields', key: 'fields', render: (v: string[]) => (
                        <Space size={4} wrap>
                          {v?.slice(0, 8).map(f => <Tag key={f} color="blue" style={{ fontSize: 9, fontFamily: 'var(--font-mono)' }}>{f}</Tag>)}
                          {v && v.length > 8 && <Tag style={{ fontSize: 9 }}>+{v.length - 8} more</Tag>}
                        </Space>
                      )},
                      { title: 'Action', dataIndex: 'action', key: 'action', width: 100, render: (v: string) => <Tag color={v === 'ANONYMIZE' ? 'green' : v === 'DELETE' ? 'red' : 'default'} style={{ fontSize: 10 }}>{v}</Tag> },
                    ]}
                  />
                </Card>
              </Col>
              <Col xs={24} md={16}>
                <Card title="Erasure Requests" style={{ background: 'var(--navy-800)', border: '1px solid var(--alpha-06)', height: '100%' }}>
                  <Table
                    size="small"
                    dataSource={erasureRequests}
                    rowKey="id"
                    pagination={false}
                    columns={[
                      { title: 'ID', dataIndex: 'id', key: 'id', width: 160, render: (v: string) => <span style={{ fontFamily: 'var(--font-mono)', fontSize: 10 }}>{v.slice(0, 8)}…{v.slice(-4)}</span> },
                      { title: 'Applicant', dataIndex: 'applicant_ref', key: 'applicant_ref', width: 140, render: (v: string) => <span style={{ fontFamily: 'var(--font-mono)', fontSize: 11 }}>{v}</span> },
                      { title: 'Status', dataIndex: 'status', key: 'status', width: 120, render: (v: string) => <StatusTag status={v} colorMap={ERASURE_STATUS_COLOR} /> },
                      { title: 'Legal Basis', dataIndex: 'legal_basis', key: 'legal_basis', width: 160, render: (v: string) => <Tag style={{ fontSize: 10, fontFamily: 'var(--font-mono)' }}>{v}</Tag> },
                      { title: 'Requested By', dataIndex: 'requested_by', key: 'requested_by', width: 140, render: (v: string) => <span style={{ fontSize: 11, color: 'var(--slate-400)' }}>{v}</span> },
                      { title: 'Reason', dataIndex: 'reason', key: 'reason', render: (v: string) => v ? <Tooltip title={v}><span style={{ fontSize: 11, color: 'var(--slate-300)' }}>{v.slice(0, 60)}{v.length > 60 ? '…' : ''}</span></Tooltip> : '—' },
                      { title: 'Verified', dataIndex: 'verified_at', key: 'verified_at', width: 100, render: (v: string) => v ? timeAgo(v) : '—' },
                      { title: 'Executed', dataIndex: 'executed_at', key: 'executed_at', width: 100, render: (v: string) => v ? timeAgo(v) : '—' },
                      { title: 'Created', dataIndex: 'created_at', key: 'created_at', width: 100, render: (v: string) => timeAgo(v) },
                    ]}
                  />
                </Card>
              </Col>
            </Row>
          </div>
        </Tabs.TabPane>

        {/* Retention Tab */}
        <Tabs.TabPane key="retention" tab="Retention Policies">
          <div style={{ padding: 24 }}>
            {retentionStatus && (
              <Row gutter={[16, 16]} style={{ marginBottom: 24 }}>
                <Col xs={24} sm={12} md={6}>
                  <Statistic title="Total Tables" value={retentionStatus.total_tables} style={{ color: 'var(--white)' }} precision={0} />
                </Col>
                <Col xs={24} sm={12} md={6}>
                  <Statistic title="Processed" value={retentionStatus.processed_tables} style={{ color: '#22c55e' }} precision={0} />
                </Col>
                <Col xs={24} sm={12} md={6}>
                  <Statistic title="Pending" value={retentionStatus.pending_tables} style={{ color: '#fbbf24' }} precision={0} />
                </Col>
                <Col xs={24} sm={12} md={6}>
                  <Statistic title="Errors" value={retentionStatus.errors} style={{ color: '#ef4444' }} precision={0} />
                </Col>
                <Col xs={24} sm={12} md={6}>
                  <Statistic title="Last Run" value={retentionStatus.last_run ? timeAgo(retentionStatus.last_run) : 'Never'} style={{ color: 'var(--slate-400)' }} valueStyle={{ fontFamily: 'var(--font-mono)', fontSize: 14 }} />
                </Col>
                <Col xs={24} sm={12} md={6}>
                  <Statistic title="Next Run" value={retentionStatus.next_run ? timeAgo(retentionStatus.next_run) : 'Scheduled'} style={{ color: 'var(--slate-400)' }} valueStyle={{ fontFamily: 'var(--font-mono)', fontSize: 14 }} />
                </Col>
              </Row>
            )}
            <Row gutter={[16, 16]}>
              <Col xs={24} md={12}>
                <Card title="Retention Policies (IRDAI Mandatory)" style={{ background: 'var(--navy-800)', border: '1px solid var(--alpha-06)', height: '100%' }}>
                  <Table
                    size="small"
                    dataSource={retentionPolicies}
                    rowKey="table_name"
                    pagination={false}
                    columns={[
                      { title: 'Table', dataIndex: 'table_name', key: 'table_name', width: 180, render: (v: string) => <span style={{ fontFamily: 'var(--font-mono)', fontSize: 11 }}>{v}</span> },
                      { title: 'Type', dataIndex: 'policy_type', key: 'policy_type', width: 120, render: (v: string) => <Tag color={v === 'INDIVIDUAL' ? 'blue' : v === 'GROUP' ? 'purple' : 'default'} style={{ fontSize: 10, fontFamily: 'var(--font-mono)' }}>{v}</Tag> },
                      { title: 'Years', dataIndex: 'retention_years', key: 'retention_years', width: 80, align: 'center', render: (v: number) => <span style={{ fontFamily: 'var(--font-mono)', fontWeight: 600 }}>{v}</span> },
                      { title: 'Active', dataIndex: 'is_active', key: 'is_active', width: 80, align: 'center', render: (v: boolean) => v ? <CheckCircleOutlined style={{ color: '#22c55e' }} /> : <CloseCircleOutlined style={{ color: '#ef4444' }} /> },
                      { title: 'Description', dataIndex: 'description', key: 'description', render: (v: string) => v ? <span style={{ fontSize: 11, color: 'var(--slate-400)' }}>{v}</span> : '—' },
                    ]}
                  />
                </Card>
              </Col>
              <Col xs={24} md={12}>
                <Card title="Retention Overrides" style={{ background: 'var(--navy-800)', border: '1px solid var(--alpha-06)', height: '100%' }}>
                  <Table
                    size="small"
                    dataSource={retentionOverrides}
                    rowKey="table_name"
                    pagination={false}
                    columns={[
                      { title: 'Table', dataIndex: 'table_name', key: 'table_name', width: 180, render: (v: string) => <span style={{ fontFamily: 'var(--font-mono)', fontSize: 11 }}>{v}</span> },
                      { title: 'Policy Type', dataIndex: 'policy_type', key: 'policy_type', width: 120, render: (v: string) => <Tag color={v === 'INDIVIDUAL' ? 'blue' : v === 'GROUP' ? 'purple' : 'default'} style={{ fontSize: 10, fontFamily: 'var(--font-mono)' }}>{v}</Tag> },
                      { title: 'Years', dataIndex: 'retention_years', key: 'retention_years', width: 80, align: 'center', render: (v: number) => <span style={{ fontFamily: 'var(--font-mono)', fontWeight: 600, color: '#fbbf24' }}>{v} (override)</span> },
                      { title: 'Reason', dataIndex: 'reason', key: 'reason', render: (v: string) => v ? <span style={{ fontSize: 11, color: 'var(--slate-400)' }}>{v}</span> : '—' },
                      { title: 'Expires', dataIndex: 'expires_at', key: 'expires_at', width: 140, render: (v: string) => v ? <span style={{ fontSize: 11, fontFamily: 'var(--font-mono)' }}>{timeAgo(v)}</span> : <span style={{ color: 'var(--slate-500)' }}>Permanent</span> },
                    ]}
                  />
                  {retentionOverrides.length === 0 && (
                    <div style={{ textAlign: 'center', color: 'var(--slate-500)', padding: 24 }}>
                      No overrides. All tables use default IRDAI retention periods.
                    </div>
                  )}
                </Card>
              </Col>
            </Row>
          </div>
        </Tabs.TabPane>

        {/* Audit & SIEM Tab */}
        <Tabs.TabPane key="audit" tab="Audit Trail & SIEM">
          <div style={{ padding: 24 }}>
            <div style={{ marginBottom: 24, display: 'flex', gap: 12, flexWrap: 'wrap' }}>
              <Tooltip title="Download JSON export">
                <Button onClick={() => complianceAPI.exportSIEM('json').then(r => { const blob = new Blob([JSON.stringify(r.data, null, 2)], { type: 'application/json' }); const url = URL.createObjectURL(blob); const a = document.createElement('a'); a.href = url; a.download = `siem-export-json-${Date.now()}.json`; a.click(); URL.revokeObjectURL(url); })} icon={<DownloadOutlined />}>Export JSON</Button>
              </Tooltip>
              <Tooltip title="Download CEF export">
                <Button onClick={() => complianceAPI.exportSIEM('cef').then(r => { const blob = new Blob([r.data], { type: 'text/plain' }); const url = URL.createObjectURL(blob); const a = document.createElement('a'); a.href = url; a.download = `siem-export-cef-${Date.now()}.cef`; a.click(); URL.revokeObjectURL(url); })} icon={<DownloadOutlined />}>Export CEF</Button>
              </Tooltip>
              <Tooltip title="Download LEEF export">
                <Button onClick={() => complianceAPI.exportSIEM('leef').then(r => { const blob = new Blob([r.data], { type: 'text/plain' }); const url = URL.createObjectURL(blob); const a = document.createElement('a'); a.href = url; a.download = `siem-export-leef-${Date.now()}.leef`; a.click(); URL.revokeObjectURL(url); })} icon={<DownloadOutlined />}>Export LEEF</Button>
              </Tooltip>
            </div>

            <Card title="Recent Audit Events" style={{ background: 'var(--navy-800)', border: '1px solid var(--alpha-06)' }}>
              <Table
                size="small"
                dataSource={auditEvents.slice(0, 50)}
                rowKey="id"
                pagination={false}
                columns={[
                  { title: 'Time', dataIndex: 'created_at', key: 'created_at', width: 120, render: (v: string) => <span style={{ fontFamily: 'var(--font-mono)', fontSize: 10 }}>{timeAgo(v)}</span> },
                  { title: 'Actor', dataIndex: 'actor_id', key: 'actor_id', width: 140, render: (v: string) => v ? <span style={{ fontFamily: 'var(--font-mono)', fontSize: 11 }}>{v}</span> : <span style={{ color: 'var(--slate-600)' }}>system</span> },
                  { title: 'Role', dataIndex: 'actor_role', key: 'actor_role', width: 100, render: (v: string) => v ? <Tag style={{ fontSize: 10, fontFamily: 'var(--font-mono)' }}>{v}</Tag> : '—' },
                  { title: 'Action', dataIndex: 'action', key: 'action', width: 120, render: (v: string) => <span style={{ fontFamily: 'var(--font-mono)', fontSize: 11, fontWeight: 600, color: '#00d4aa' }}>{v}</span> },
                  { title: 'Resource', dataIndex: 'resource_type', key: 'resource_type', width: 120, render: (v: string) => <Tag color="blue" style={{ fontSize: 10, fontFamily: 'var(--font-mono)' }}>{v}</Tag> },
                  { title: 'Resource ID', dataIndex: 'resource_id', key: 'resource_id', width: 180, render: (v: string) => v ? <span style={{ fontFamily: 'var(--font-mono)', fontSize: 10 }}>{v.slice(0, 8)}…{v.slice(-4)}</span> : '—' },
                  { title: 'IP', dataIndex: 'ip_address', key: 'ip_address', width: 120, render: (v: string) => v ? <span style={{ fontFamily: 'var(--font-mono)', fontSize: 10 }}>{v}</span> : '—' },
                  { title: 'Changes', dataIndex: 'changes', key: 'changes', render: (v: Record<string, any>) => v && Object.keys(v).length > 0 ? (
                        <Tooltip title={JSON.stringify(v, null, 2)}>
                          <span style={{ fontFamily: 'var(--font-mono)', fontSize: 10, color: 'var(--slate-400)' }}>
                            {Object.keys(v).join(', ')}
                          </span>
                        </Tooltip>
                      ) : '—' },
                ]}
              />
            </Card>
          </div>
        </Tabs.TabPane>
      </Tabs>
    </div>
  )
}