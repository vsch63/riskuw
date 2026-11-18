import { useState, useEffect, useCallback } from 'react'
import {
  Tabs, Spin, Button, Input, message, Alert, Divider, Tag, Tooltip, Popconfirm, Table
} from 'antd'
import {
  RobotOutlined, FileTextOutlined, BulbOutlined, ExclamationCircleOutlined,
  CheckCircleOutlined, CloseCircleOutlined, EditOutlined, SendOutlined,
  LoadingOutlined, BarChartOutlined, ReloadOutlined, CopyOutlined
} from '@ant-design/icons'
import { apiErrorMessage, copilotAPI } from '../api/client'


interface CopilotPanelProps {
  caseId: string
  tenantId: string
  onClose: () => void
}

interface CopilotRun {
  run_id: string
  status: string
  output?: any
  sources?: any[]
  model_id?: string
  prompt_version?: string
  error?: string
}

interface GuidelinePassage {
  doc_id: string
  version: string
  page?: number
  section_heading?: string
  content: string
  similarity_score: number
}

interface GuidelineAskResponse {
  answer: string
  passages: GuidelinePassage[]
  found: boolean
}

type TabKey = 'summary' | 'explain' | 'guidelines' | 'analytics'

export default function CopilotPanel({ caseId, tenantId, onClose }: CopilotPanelProps) {
  const [activeTab, setActiveTab] = useState<TabKey>('summary')
  const [loading, setLoading] = useState<string | null>(null)
  const [summaryRun, setSummaryRun] = useState<CopilotRun | null>(null)
  const [explainRun, setExplainRun] = useState<CopilotRun | null>(null)
  const [guidelineResult, setGuidelineResult] = useState<GuidelineAskResponse | null>(null)
  const [analytics, setAnalytics] = useState<any>(null)
  const [question, setQuestion] = useState('')
  const [feedbackText, setFeedbackText] = useState('')
  const [pollInterval, setPollInterval] = useState<NodeJS.Timeout | null>(null)

  // Poll for run status
  const pollRunStatus = useCallback(async (runId: string, setRun: (run: CopilotRun) => void) => {
    try {
      const response = await copilotAPI.getRunStatus(runId)
      const run = response.data
      console.log('[CopilotPanel] Poll status for', runId, ':', run.status, run.output ? 'has output' : 'no output')
      setRun(run)
      if (run.status === 'completed' || run.status === 'failed') {
        if (pollInterval) {
          clearInterval(pollInterval)
          setPollInterval(null)
        }
      }
    } catch (error) {
      console.error('Failed to poll run status:', error)
      if (pollInterval) {
        clearInterval(pollInterval)
        setPollInterval(null)
      }
    }
  }, [pollInterval])

  const startPolling = useCallback((runId: string, setRun: (run: CopilotRun) => void) => {
    if (pollInterval) clearInterval(pollInterval)
    const interval = setInterval(() => pollRunStatus(runId, setRun), 2000)
    setPollInterval(interval)
    // Immediate poll
    pollRunStatus(runId, setRun)
  }, [pollInterval, pollRunStatus])

  const handleGenerateSummary = async () => {
    setLoading('summary')
    try {
      console.log('[CopilotPanel] Generating summary for caseId:', caseId)
      const response = await copilotAPI.generateSummary(caseId)
      console.log('[CopilotPanel] Generate summary response:', response.data)
      const runId = response.data.run_id
      setSummaryRun({ run_id: runId, status: 'pending' })
      startPolling(runId, setSummaryRun)
    } catch (error) {
      console.error('[CopilotPanel] Generate summary error:', error)
      message.error(apiErrorMessage(error, 'Failed to generate summary'))
    } finally {
      setLoading(null)
    }
  }

  const handleExplainDecision = async () => {
    setLoading('explain')
    try {
      const response = await copilotAPI.explainDecision(caseId)
      const runId = response.data.run_id
      setExplainRun({ run_id: runId, status: 'pending' })
      startPolling(runId, setExplainRun)
    } catch (error) {
      message.error(apiErrorMessage(error, 'Failed to explain decision'))
    } finally {
      setLoading(null)
    }
  }

  const handleAskGuidelines = async () => {
    if (!question.trim()) return
    setLoading('guidelines')
    try {
      const response = await copilotAPI.askGuidelines({
        question: question.trim(),
        case_id: caseId,
      })
      setGuidelineResult(response.data)
    } catch (error) {
      message.error(apiErrorMessage(error, 'Failed to get answer'))
    } finally {
      setLoading(null)
    }
  }

  const handleSubmitFeedback = async (runId: string, action: 'accepted' | 'edited' | 'dismissed' | 'escalated') => {
    try {
      await copilotAPI.submitFeedback({
        run_id: runId,
        action,
        edited_text: action === 'edited' ? feedbackText : undefined,
        reason: feedbackText || undefined,
      })
      message.success(`Feedback "${action}" recorded`)
      setFeedbackText('')
    } catch (error) {
      message.error(apiErrorMessage(error, 'Failed to submit feedback'))
    }
  }

  const handleLoadAnalytics = async () => {
    setLoading('analytics')
    try {
      const response = await copilotAPI.getOverrideAnalytics()
      setAnalytics(response.data)
    } catch (error) {
      message.error(apiErrorMessage(error, 'Failed to load analytics'))
    } finally {
      setLoading(null)
    }
  }

  // Load analytics when analytics tab is activated
  useEffect(() => {
    if (activeTab === 'analytics' && !analytics) {
      handleLoadAnalytics()
    }
  }, [activeTab, analytics])

  // Cleanup on unmount
  useEffect(() => {
    return () => {
      if (pollInterval) clearInterval(pollInterval)
    }
  }, [pollInterval])

  const renderSummary = () => {
    const run = summaryRun
    console.log('[CopilotPanel] renderSummary - run:', run, 'loading:', loading)
    if (!run) {
      return (
        <div style={{ textAlign: 'center', padding: 40 }}>
          <p style={{ color: 'var(--slate-500)', marginBottom: 16 }}>
            Generate a concise case summary with referral reasons, exposure snapshot, requirements, and attention items.
          </p>
          <Button
            type="primary"
            icon={<RobotOutlined />}
            loading={loading === 'summary'}
            onClick={handleGenerateSummary}
            size="large"
          >
            Generate Summary
          </Button>
        </div>
      )
    }

    if (run.status === 'pending' || run.status === 'running') {
      return (
        <div style={{ textAlign: 'center', padding: 40 }}>
          <Spin size="large" tip="Generating summary..." />
          <div style={{ marginTop: 12, color: 'var(--slate-400)', fontSize: 13 }}>
            Run ID: <code style={{ fontSize: 11 }}>{run.run_id.slice(0, 8)}...</code>
          </div>
        </div>
      )
    }

    if (run.status === 'failed') {
      return (
        <Alert
          message="Summary generation failed"
          description={run.error || 'Unknown error'}
          type="error"
          showIcon
          style={{ marginBottom: 16 }}
        />
      )
    }

    // Completed - render output
    const output = run.output
    if (!output) return <div>No output available</div>

    return (
      <div style={{ fontSize: 13, lineHeight: 1.7, color: 'var(--slate-300)' }}>
        <div style={{ marginBottom: 16 }}>
          <strong style={{ color: 'var(--teal-400)', fontSize: 14 }}>{output.headline || 'Case Summary'}</strong>
        </div>

        {output.referral_reasons?.length > 0 && (
          <div style={{ marginBottom: 16 }}>
            <div style={{ fontSize: 11, color: '#6b7280', textTransform: 'uppercase', letterSpacing: '0.06em', marginBottom: 8 }}>
              Referral Reasons
            </div>
            {output.referral_reasons.map((r: any, i: number) => (
              <div key={i} style={{ marginBottom: 6, padding: '8px 12px', background: 'var(--alpha-03)', borderRadius: 6, border: '1px solid var(--alpha-06)' }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', gap: 8 }}>
                  <span>{r.text}</span>
                  <Tag style={{ fontSize: 9 }}>{r.source_ref}</Tag>
                </div>
              </div>
            ))}
          </div>
        )}

        {output.exposure && (
          <div style={{ marginBottom: 16, padding: '12px', background: 'rgba(0,212,170,0.05)', border: '1px solid rgba(0,212,170,0.15)', borderRadius: 8 }}>
            <div style={{ fontSize: 11, color: '#6b7280', textTransform: 'uppercase', letterSpacing: '0.06em', marginBottom: 8 }}>
              Exposure Snapshot
            </div>
            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr 1fr', gap: 12, fontSize: 12 }}>
              <div><strong>SAR:</strong> {output.exposure.sar_total}</div>
              <div><strong>FCL:</strong> {output.exposure.fcl_status}</div>
              <div><strong>NML:</strong> {output.exposure.nml_status}</div>
            </div>
            {output.exposure.notes?.length > 0 && (
              <div style={{ marginTop: 8, fontSize: 11, color: 'var(--slate-400)' }}>
                {output.exposure.notes.map((n: string, i: number) => <div key={i}>• {n}</div>).join('')}
              </div>
            )}
          </div>
        )}

        {output.requirements && (
          <div style={{ marginBottom: 16 }}>
            <div style={{ fontSize: 11, color: '#6b7280', textTransform: 'uppercase', letterSpacing: '0.06em', marginBottom: 8 }}>
              Requirements
            </div>
            {output.requirements.open?.length > 0 && (
              <div style={{ marginBottom: 8 }}>
                <strong style={{ color: '#fbbf24' }}>Open:</strong>
                {output.requirements.open.map((r: any, i: number) => (
                  <div key={i} style={{ fontSize: 12, marginLeft: 12, marginTop: 4 }}>• {r.type}: {r.description}</div>
                ))}
              </div>
            )}
            {output.requirements.received?.length > 0 && (
              <div>
                <strong style={{ color: '#22c55e' }}>Received:</strong>
                {output.requirements.received.map((r: any, i: number) => (
                  <div key={i} style={{ fontSize: 12, marginLeft: 12, marginTop: 4 }}>• {r.type}: {r.description}</div>
                ))}
              </div>
            )}
          </div>
        )}

        {output.attention_items?.length > 0 && (
          <div style={{ marginBottom: 16 }}>
            <div style={{ fontSize: 11, color: '#6b7280', textTransform: 'uppercase', letterSpacing: '0.06em', marginBottom: 8 }}>
              Attention Items
            </div>
            {output.attention_items.map((item: any, i: number) => (
              <div key={i} style={{ marginBottom: 6, padding: '8px 12px', background: 'rgba(239,68,68,0.1)', border: '1px solid rgba(239,68,68,0.2)', borderRadius: 6 }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', gap: 8 }}>
                  <span>{item.text}</span>
                  <Tag color={item.severity === 'HIGH' ? 'red' : item.severity === 'MEDIUM' ? 'orange' : 'blue'} style={{ fontSize: 9 }}>
                    {item.severity}
                  </Tag>
                </div>
                {item.source_ref && <div style={{ fontSize: 10, color: 'var(--slate-500)', marginTop: 2 }}>{item.source_ref}</div>}
              </div>
            ))}
          </div>
        )}

        {output.limitations?.length > 0 && (
          <Alert
            message="Limitations"
            description={output.limitations.join('; ')}
            type="warning"
            showIcon
            style={{ marginBottom: 16, fontSize: 11 }}
          />
        )}

        {/* Feedback actions */}
        <Divider style={{ marginBottom: 16 }} />
        <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
          <Button
            size="small"
            icon={<CheckCircleOutlined />}
            onClick={() => handleSubmitFeedback(run.run_id, 'accepted')}
            style={{ background: 'rgba(34,197,94,0.15)', borderColor: 'rgba(34,197,94,0.3)', color: '#22c55e' }}
          >
            Accepted
          </Button>
          <Button
            size="small"
            icon={<EditOutlined />}
            onClick={() => handleSubmitFeedback(run.run_id, 'edited')}
            style={{ background: 'rgba(96,165,250,0.15)', borderColor: 'rgba(96,165,250,0.3)', color: '#60a5fa' }}
          >
            Edited
          </Button>
          <Button
            size="small"
            icon={<CloseCircleOutlined />}
            onClick={() => handleSubmitFeedback(run.run_id, 'dismissed')}
            style={{ background: 'rgba(239,68,68,0.15)', borderColor: 'rgba(239,68,68,0.3)', color: '#f87171' }}
          >
            Dismissed
          </Button>
          <Button
            size="small"
            icon={<ExclamationCircleOutlined />}
            onClick={() => handleSubmitFeedback(run.run_id, 'escalated')}
            style={{ background: 'rgba(192,132,252,0.15)', borderColor: 'rgba(192,132,252,0.3)', color: '#c084fc' }}
          >
            Escalated
          </Button>
        </div>

        {feedbackText && (
          <div style={{ marginTop: 12 }}>
            <Input.TextArea
              rows={2}
              placeholder="Optional: edited text or reason..."
              value={feedbackText}
              onChange={e => setFeedbackText(e.target.value)}
              size="small"
            />
          </div>
        )}

        <div style={{ marginTop: 12, fontSize: 10, color: 'var(--slate-500)' }}>
          Model: {run.model_id || 'unknown'} • Prompt: {run.prompt_version || 'unknown'}
          <Button size="small" icon={<ReloadOutlined />} onClick={handleGenerateSummary} style={{ marginLeft: 12 }}>
            Regenerate
          </Button>
        </div>
      </div>
    )
  }

  const renderExplain = () => {
    const run = explainRun
    if (!run) {
      return (
        <div style={{ textAlign: 'center', padding: 40 }}>
          <p style={{ color: 'var(--slate-500)', marginBottom: 16 }}>
            Get a detailed explanation of why this case was referred or declined, including triggered rules, exposure analysis, and outstanding requirements.
          </p>
          <Button
            type="primary"
            icon={<BulbOutlined />}
            loading={loading === 'explain'}
            onClick={handleExplainDecision}
            size="large"
          >
            Explain Decision
          </Button>
        </div>
      )
    }

    if (run.status === 'pending' || run.status === 'running') {
      return (
        <div style={{ textAlign: 'center', padding: 40 }}>
          <Spin size="large" tip="Analyzing decision..." />
          <div style={{ marginTop: 12, color: 'var(--slate-400)', fontSize: 13 }}>
            Run ID: <code style={{ fontSize: 11 }}>{run.run_id.slice(0, 8)}...</code>
          </div>
        </div>
      )
    }

    if (run.status === 'failed') {
      return (
        <Alert
          message="Explanation generation failed"
          description={run.error || 'Unknown error'}
          type="error"
          showIcon
          style={{ marginBottom: 16 }}
        />
      )
    }

    const output = run.output
    if (!output) return <div>No output available</div>

    return (
      <div style={{ fontSize: 13, lineHeight: 1.7, color: 'var(--slate-300)' }}>
        {output.why_referred?.length > 0 && (
          <div style={{ marginBottom: 16 }}>
            <div style={{ fontSize: 11, color: '#6b7280', textTransform: 'uppercase', letterSpacing: '0.06em', marginBottom: 8 }}>
              Why Referred
            </div>
            {output.why_referred.map((r: any, i: number) => (
              <div key={i} style={{ marginBottom: 6, padding: '8px 12px', background: 'var(--alpha-03)', borderRadius: 6, border: '1px solid var(--alpha-06)' }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', gap: 8 }}>
                  <span>{r.text}</span>
                  <Tag style={{ fontSize: 9 }}>{r.source_ref}</Tag>
                </div>
              </div>
            ))}
          </div>
        )}

        {output.triggered_rules?.length > 0 && (
          <div style={{ marginBottom: 16 }}>
            <div style={{ fontSize: 11, color: '#6b7280', textTransform: 'uppercase', letterSpacing: '0.06em', marginBottom: 8 }}>
              Triggered Rules
            </div>
            {output.triggered_rules.map((rule: any, i: number) => (
              <div key={i} style={{ marginBottom: 8, padding: '10px 12px', background: 'var(--alpha-03)', borderRadius: 6, border: '1px solid var(--alpha-06)' }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 4 }}>
                  <strong>{rule.rule_name} ({rule.rule_id})</strong>
                  {rule.hard_stop && <Tag color="red" style={{ fontSize: 9 }}>Hard Stop</Tag>}
                </div>
                <div style={{ fontSize: 11, color: 'var(--slate-400)' }}>{rule.rationale}</div>
                <div style={{ fontSize: 10, color: 'var(--slate-500)', marginTop: 4 }}>
                  Inputs: {JSON.stringify(rule.inputs)} → Result: {JSON.stringify(rule.result)}
                </div>
              </div>
            ))}
          </div>
        )}

        {output.exposure_analysis && (
          <div style={{ marginBottom: 16, padding: '12px', background: 'rgba(0,212,170,0.05)', border: '1px solid rgba(0,212,170,0.15)', borderRadius: 8 }}>
            <div style={{ fontSize: 11, color: '#6b7280', textTransform: 'uppercase', letterSpacing: '0.06em', marginBottom: 8 }}>
              Exposure Analysis
            </div>
            <div style={{ fontSize: 12 }}>{output.exposure_analysis.sar_vs_fcl || output.exposure_analysis.sar_vs_fcl === 0 ? output.exposure_analysis.sar_vs_fcl : '—'}</div>
            <div style={{ fontSize: 12, marginTop: 4 }}>NML: {output.exposure_analysis.nml_status}</div>
            {output.exposure_analysis.notes?.length > 0 && (
              <div style={{ marginTop: 8, fontSize: 11, color: 'var(--slate-400)' }}>
                {output.exposure_analysis.notes.map((n: string, i: number) => <div key={i}>• {n}</div>).join('')}
              </div>
            )}
          </div>
        )}

        {output.outstanding_requirements?.length > 0 && (
          <div style={{ marginBottom: 16 }}>
            <div style={{ fontSize: 11, color: '#6b7280', textTransform: 'uppercase', letterSpacing: '0.06em', marginBottom: 8 }}>
              Outstanding Requirements
            </div>
            {output.outstanding_requirements.map((r: any, i: number) => (
              <div key={i} style={{ marginBottom: 6, padding: '8px 12px', background: 'rgba(251,191,36,0.1)', border: '1px solid rgba(251,191,36,0.2)', borderRadius: 6 }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', gap: 8 }}>
                  <span>{r.type}: {r.description}</span>
                  <Tag style={{ fontSize: 9 }}>{r.source_ref}</Tag>
                </div>
              </div>
            ))}
          </div>
        )}

        {output.applicable_guidelines?.length > 0 && (
          <div style={{ marginBottom: 16 }}>
            <div style={{ fontSize: 11, color: '#6b7280', textTransform: 'uppercase', letterSpacing: '0.06em', marginBottom: 8 }}>
              Applicable Guidelines
            </div>
            {output.applicable_guidelines.map((g: any, i: number) => (
              <div key={i} style={{ marginBottom: 6, padding: '8px 12px', background: 'rgba(96,165,250,0.1)', border: '1px solid rgba(96,165,250,0.2)', borderRadius: 6 }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', gap: 8 }}>
                  <span>{g.title || g.doc_id}</span>
                  <Tag style={{ fontSize: 9 }}>{g.source_ref || g.doc_id}</Tag>
                </div>
                {g.summary && <div style={{ fontSize: 11, color: 'var(--slate-400)', marginTop: 2 }}>{g.summary}</div>}
              </div>
            ))}
          </div>
        )}

        {output.underwriter_attention?.length > 0 && (
          <div style={{ marginBottom: 16 }}>
            <div style={{ fontSize: 11, color: '#6b7280', textTransform: 'uppercase', letterSpacing: '0.06em', marginBottom: 8 }}>
              Underwriter Attention
            </div>
            {output.underwriter_attention.map((item: any, i: number) => (
              <div key={i} style={{ marginBottom: 6, padding: '8px 12px', background: 'rgba(192,132,252,0.1)', border: '1px solid rgba(192,132,252,0.2)', borderRadius: 6 }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', gap: 8 }}>
                  <span>{item.text}</span>
                  <Tag color={item.priority === 'HIGH' ? 'red' : item.priority === 'MEDIUM' ? 'orange' : 'blue'} style={{ fontSize: 9 }}>
                    {item.priority}
                  </Tag>
                </div>
                {item.source_ref && <div style={{ fontSize: 10, color: 'var(--slate-500)', marginTop: 2 }}>{item.source_ref}</div>}
              </div>
            ))}
          </div>
        )}

        {/* Feedback actions */}
        <Divider style={{ marginBottom: 16 }} />
        <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
          <Button
            size="small"
            icon={<CheckCircleOutlined />}
            onClick={() => handleSubmitFeedback(run.run_id, 'accepted')}
            style={{ background: 'rgba(34,197,94,0.15)', borderColor: 'rgba(34,197,94,0.3)', color: '#22c55e' }}
          >
            Accepted
          </Button>
          <Button
            size="small"
            icon={<EditOutlined />}
            onClick={() => handleSubmitFeedback(run.run_id, 'edited')}
            style={{ background: 'rgba(96,165,250,0.15)', borderColor: 'rgba(96,165,250,0.3)', color: '#60a5fa' }}
          >
            Edited
          </Button>
          <Button
            size="small"
            icon={<CloseCircleOutlined />}
            onClick={() => handleSubmitFeedback(run.run_id, 'dismissed')}
            style={{ background: 'rgba(239,68,68,0.15)', borderColor: 'rgba(239,68,68,0.3)', color: '#f87171' }}
          >
            Dismissed
          </Button>
          <Button
            size="small"
            icon={<ExclamationCircleOutlined />}
            onClick={() => handleSubmitFeedback(run.run_id, 'escalated')}
            style={{ background: 'rgba(192,132,252,0.15)', borderColor: 'rgba(192,132,252,0.3)', color: '#c084fc' }}
          >
            Escalated
          </Button>
        </div>

        {feedbackText && (
          <div style={{ marginTop: 12 }}>
            <Input.TextArea
              rows={2}
              placeholder="Optional: edited text or reason..."
              value={feedbackText}
              onChange={e => setFeedbackText(e.target.value)}
              size="small"
            />
          </div>
        )}

        <div style={{ marginTop: 12, fontSize: 10, color: 'var(--slate-500)' }}>
          Model: {run.model_id || 'unknown'} • Prompt: {run.prompt_version || 'unknown'}
          <Button size="small" icon={<ReloadOutlined />} onClick={handleExplainDecision} style={{ marginLeft: 12 }}>
            Regenerate
          </Button>
        </div>
      </div>
    )
  }

  const renderGuidelines = () => {
    return (
      <div style={{ display: 'flex', flexDirection: 'column', height: '100%' }}>
        <div style={{ padding: 16, borderBottom: '1px solid var(--alpha-06)' }}>
          <Input.TextArea
            rows={3}
            placeholder="Ask a question about underwriting guidelines (e.g., 'What are the medical requirements for high SAR cases?')"
            value={question}
            onChange={e => setQuestion(e.target.value)}
            size="large"
            style={{ marginBottom: 12 }}
          />
          <Button
            type="primary"
            icon={<SendOutlined />}
            loading={loading === 'guidelines'}
            onClick={handleAskGuidelines}
            size="large"
          >
            Ask Guidelines
          </Button>
        </div>

        <div style={{ flex: 1, overflow: 'auto', padding: 16 }}>
          {guidelineResult && (
            <>
              <div style={{ marginBottom: 16, fontSize: 13, lineHeight: 1.7, color: 'var(--slate-300)' }}>
                <strong style={{ color: 'var(--teal-400)' }}>Answer:</strong>
                <div style={{ marginTop: 8 }}>{guidelineResult.answer}</div>
              </div>

              {guidelineResult.found && guidelineResult.passages.length > 0 && (
                <div>
                  <Divider>Referenced Passages</Divider>
                  {guidelineResult.passages.map((passage, i) => (
                    <div key={i} style={{ marginBottom: 16, padding: 12, background: 'var(--alpha-03)', borderRadius: 6, border: '1px solid var(--alpha-06)' }}>
                      <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 8 }}>
                        <div>
                          <strong style={{ color: 'var(--slate-200)' }}>{passage.section_heading || 'Untitled Section'}</strong>
                          <span style={{ marginLeft: 8, fontSize: 11, color: 'var(--slate-500)' }}>
                            v{passage.version} • Page {passage.page || '—'}
                          </span>
                        </div>
                        <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                          <Tag style={{ fontSize: 10 }}>{(passage.similarity_score * 100).toFixed(0)}% match</Tag>
                          <Tag style={{ fontSize: 9 }}>{passage.doc_id.slice(0, 8)}...</Tag>
                        </div>
                      </div>
                      <div style={{ fontSize: 12, color: 'var(--slate-400)', lineHeight: 1.6 }}>
                        {passage.content.slice(0, 500)}{passage.content.length > 500 ? '...' : ''}
                      </div>
                    </div>
                  ))}
                </div>
              )}

              {!guidelineResult.found && (
                <Alert
                  message="No relevant guidelines found"
                  description="Try rephrasing your question or check if approved guidelines exist for this product/reinsurer combination."
                  type="info"
                  showIcon
                />
              )}
            </>
          )}
        </div>
      </div>
    )
  }

  const renderAnalytics = () => {
    if (!analytics) {
      return (
        <div style={{ textAlign: 'center', padding: 40 }}>
          <p style={{ color: 'var(--slate-500)', marginBottom: 16 }}>
            View override analytics aggregated from underwriting decisions.
          </p>
          <Button
            type="primary"
            icon={<ReloadOutlined />}
            loading={loading === 'analytics'}
            onClick={handleLoadAnalytics}
            size="large"
          >
            Load Analytics
          </Button>
        </div>
      )
    }

    return (
      <div style={{ padding: 16, fontSize: 13, color: 'var(--slate-300)' }}>
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(4, 1fr)', gap: 16, marginBottom: 24 }}>
          <div style={{ padding: 16, background: 'var(--alpha-03)', borderRadius: 8, border: '1px solid var(--alpha-06)' }}>
            <div style={{ fontSize: 11, color: '#6b7280', textTransform: 'uppercase', letterSpacing: '0.06em' }}>Total Decisions</div>
            <div style={{ fontSize: 24, fontWeight: 700, color: 'var(--slate-200)', marginTop: 4 }}>{analytics.total_decisions}</div>
          </div>
          <div style={{ padding: 16, background: 'var(--alpha-03)', borderRadius: 8, border: '1px solid var(--alpha-06)' }}>
            <div style={{ fontSize: 11, color: '#6b7280', textTransform: 'uppercase', letterSpacing: '0.06em' }}>Override Rate</div>
            <div style={{ fontSize: 24, fontWeight: 700, color: '#fbbf24', marginTop: 4 }}>{(analytics.override_rate * 100).toFixed(1)}%</div>
          </div>
          <div style={{ padding: 16, background: 'var(--alpha-03)', borderRadius: 8, border: '1px solid var(--alpha-06)' }}>
            <div style={{ fontSize: 11, color: '#6b7280', textTransform: 'uppercase', letterSpacing: '0.06em' }}>TAT P50</div>
            <div style={{ fontSize: 24, fontWeight: 700, color: 'var(--slate-200)', marginTop: 4 }}>{analytics.turnaround_p50.toFixed(1)}h</div>
          </div>
          <div style={{ padding: 16, background: 'var(--alpha-03)', borderRadius: 8, border: '1px solid var(--alpha-06)' }}>
            <div style={{ fontSize: 11, color: '#6b7280', textTransform: 'uppercase', letterSpacing: '0.06em' }}>TAT P95</div>
            <div style={{ fontSize: 24, fontWeight: 700, color: 'var(--slate-200)', marginTop: 4 }}>{analytics.turnaround_p95.toFixed(1)}h</div>
          </div>
        </div>

        <Divider>By Rule</Divider>
        <div style={{ marginTop: 12, maxHeight: 200, overflow: 'auto' }}>
          {analytics.by_rule?.length > 0 ? (
            <Table
              columns={[
                { title: 'Rule', dataIndex: 'rule_id', width: 150 },
                { title: 'Name', dataIndex: 'rule_name', width: 200 },
                { title: 'Total', dataIndex: 'total', width: 80 },
                { title: 'Overrides', dataIndex: 'overrides', width: 80 },
                { title: 'Rate', dataIndex: 'override_rate', width: 100, render: (v: number) => `${(v * 100).toFixed(1)}%` },
              ]}
              dataSource={analytics.by_rule}
              pagination={false}
              size="small"
            />
          ) : (
            <div style={{ textAlign: 'center', padding: 20, color: 'var(--slate-500)' }}>No data</div>
          )}
        </div>

        <Divider style={{ marginTop: 24 }}>By Product</Divider>
        <div style={{ marginTop: 12, maxHeight: 200, overflow: 'auto' }}>
          {analytics.by_product?.length > 0 ? (
            <Table
              columns={[
                { title: 'Product', dataIndex: 'product_code', width: 150 },
                { title: 'Total', dataIndex: 'total', width: 80 },
                { title: 'Overrides', dataIndex: 'overrides', width: 80 },
                { title: 'Rate', dataIndex: 'override_rate', width: 100, render: (v: number) => `${(v * 100).toFixed(1)}%` },
              ]}
              dataSource={analytics.by_product}
              pagination={false}
              size="small"
            />
          ) : (
            <div style={{ textAlign: 'center', padding: 20, color: 'var(--slate-500)' }}>No data</div>
          )}
        </div>

        <Divider style={{ marginTop: 24 }}>By Underwriter</Divider>
        <div style={{ marginTop: 12, maxHeight: 200, overflow: 'auto' }}>
          {analytics.by_underwriter?.length > 0 ? (
            <Table
              columns={[
                { title: 'Underwriter', dataIndex: 'underwriter', width: 200 },
                { title: 'Total', dataIndex: 'total', width: 80 },
                { title: 'Overrides', dataIndex: 'overrides', width: 80 },
                { title: 'Rate', dataIndex: 'override_rate', width: 100, render: (v: number) => `${(v * 100).toFixed(1)}%` },
              ]}
              dataSource={analytics.by_underwriter}
              pagination={false}
              size="small"
            />
          ) : (
            <div style={{ textAlign: 'center', padding: 20, color: 'var(--slate-500)' }}>No data</div>
          )}
        </div>

        <div style={{ marginTop: 16, fontSize: 10, color: 'var(--slate-500)' }}>
          Period: {analytics.period_start} to {analytics.period_end}
          <Button size="small" icon={<ReloadOutlined />} onClick={handleLoadAnalytics} style={{ marginLeft: 12 }}>
            Refresh
          </Button>
        </div>
      </div>
    )
  }

  return (
    <div style={{ height: '100%', display: 'flex', flexDirection: 'column', background: 'var(--navy-900)' }}>
      <div style={{ padding: '16px 20px', borderBottom: '1px solid var(--alpha-06)', background: 'var(--navy-800)' }}>
        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
          <span style={{ fontWeight: 600, color: 'var(--slate-200)', fontSize: 14 }}>
            <RobotOutlined style={{ marginRight: 8, color: 'var(--teal-400)' }} />
            AI Copilot
          </span>
          <Tooltip title="Close">
            <button onClick={onClose} style={{ background: 'none', border: 'none', cursor: 'pointer', color: 'var(--slate-500)', padding: 4 }}>
              <CloseCircleOutlined />
            </button>
          </Tooltip>
        </div>
      </div>

      <Tabs
        activeKey={activeTab}
        onChange={setActiveTab}
        style={{ flex: 1, overflow: 'hidden' }}
        items={[
          { key: 'summary', label: 'Case Summary', icon: <FileTextOutlined />, children: renderSummary() },
          { key: 'explain', label: 'Explain Decision', icon: <BulbOutlined />, children: renderExplain() },
          { key: 'guidelines', label: 'Guideline Q&A', icon: <RobotOutlined />, children: renderGuidelines() },
          { key: 'analytics', label: 'Override Analytics', icon: <BarChartOutlined />, children: renderAnalytics() },
        ]}
      />
    </div>
  )
}

