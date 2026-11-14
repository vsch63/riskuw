import { GSTModalConfigTab } from './GSTModalConfigTab'
// ══════════════════════════════════════════════════════════════════════════════
// PremiumFormulaTab.tsx
// Drop into ProductConfigPage as a new tab: 💰 Premium Formula
//
// Add to tabs array in ProductConfigPage.tsx:
//   import PremiumFormulaTab from './PremiumFormulaTab'   (or paste inline)
//   { key: 'premium-formula', label: '💰 Premium Formula',
//     children: selected ? <PremiumFormulaTab code={selected}/> : null }
//
// Add to nginx proxy: premium-formula
// Add to main.py:
//   from routers.premium_formula import router as pf_router
//   app.include_router(pf_router)
// ══════════════════════════════════════════════════════════════════════════════

import { useEffect, useState } from 'react'
import {
  Table, Button, Modal, Form, Input, Select, InputNumber,
  Switch, Spin, message, Tag, Popconfirm, Space, Tabs, Divider, Alert, Tooltip,
} from 'antd'
import {
  PlusOutlined, DeleteOutlined, EditOutlined,
  PlayCircleOutlined, SaveOutlined, ArrowUpOutlined, ArrowDownOutlined,
  InfoCircleOutlined, BulbOutlined,
} from '@ant-design/icons'
import { api } from '../api/client'
import { Titled } from '../components/ColHint'
import {
  CONTEXT_FIELDS,
  FORMULA_PARAMETERS,
  FORMULA_TYPE_OPTIONS,
} from '../utils/formulaRegistry'

const { Option, OptGroup } = Select
const { TextArea } = Input

// ── Types ─────────────────────────────────────────────────────────────────────
interface FormulaStep {
  id?: string
  seq_no: number
  description?: string
  operator: string
  factor: number
  parameter_type: string | null
  user_value?: number | null
  user_label?: string | null
  context_key?: string | null
  reference_table_id?: string | null
  condition?: any
  scale_id?: string | null
  scale_name?: string | null
}

interface Formula {
  id?: string
  formula_name: string
  description?: string
  formula_type: string
  is_active: boolean
  effective_date: string
  expiry_date?: string
  step_count?: number
  steps?: FormulaStep[]
}

interface AvailableScale {
  id: string
  name: string
  scale_type: string
  premium_output_type?: string | null
}

// ── Constants ─────────────────────────────────────────────────────────────────
const OPERATORS = [
  { value: '+', label: '+ Add', help: 'Add the selected value to the running result' },
  { value: '-', label: '− Subtract', help: 'Subtract the selected value from the running result' },
  { value: '*', label: '× Multiply', help: 'Multiply the running result by the selected value' },
  { value: '/', label: '÷ Divide', help: 'Divide the running result by the selected value' },
  { value: '%', label: '% Percent of', help: 'Set the running result to the selected percentage of itself' },
]

const PARAMETER_TYPES = FORMULA_PARAMETERS
const FORMULA_TYPES = FORMULA_TYPE_OPTIONS

const card: React.CSSProperties = {
  background: 'var(--alpha-02)',
  border: '1px solid var(--alpha-07)',
  borderRadius: 10, padding: '20px 24px', marginBottom: 16,
}
const secTitle: React.CSSProperties = {
  fontSize: 11, fontWeight: 600, color: '#6b7280',
  textTransform: 'uppercase', letterSpacing: '0.08em', marginBottom: 16,
}
const MS = {
  content: { background: 'var(--navy-800)', border: '1px solid var(--alpha-09)' },
  header:  { background: 'var(--navy-800)' },
  footer:  { background: 'var(--navy-800)' },
}

type UserLabel = {
  label_key: string
  label_name: string
  data_type: string
  default_value?: string | null
  prefix?: string | null
  suffix?: string | null
  description?: string | null
}

const OPERATOR_HELP: Record<string, string> = Object.fromEntries(
  OPERATORS.map(op => [op.value, op.help]),
)

function parameterLabel(step: FormulaStep, userLabels: UserLabel[]) {
  if (step.parameter_type === 'USER_VALUE') return step.user_value == null ? 'a fixed number' : String(step.user_value)
  if (step.parameter_type === 'USER_LABEL') {
    const label = userLabels.find(l => l.label_key === step.user_label)
    return label ? `${label.label_name} (${label.label_key})` : step.user_label || 'a proposal input'
  }
  if (step.parameter_type === 'RATE_SCALE') return step.scale_id ? 'the selected rate scale' : 'a rate scale'
  if (step.parameter_type === 'CONTEXT_FIELD') {
    return CONTEXT_FIELDS.find(f => f.key === step.context_key)?.label || step.context_key || 'a typed context field'
  }
  return PARAMETER_TYPES.find(p => p.value === step.parameter_type)?.label || 'a value'
}

function stepSentence(step: FormulaStep, userLabels: UserLabel[]) {
  const source = parameterLabel(step, userLabels)
  const factor = Number(step.factor ?? 1)
  const factorText = factor === 1 ? '' : ` × ${factor}`
  if (step.operator === '+') return `Add ${source}${factorText} to the running result.`
  if (step.operator === '-') return `Subtract ${source}${factorText} from the running result.`
  if (step.operator === '*') return `Multiply the running result by ${source}${factorText}.`
  if (step.operator === '/') return `Divide the running result by ${source}${factorText}.`
  return `Use ${source}${factorText}% of the running result. A value of 0% produces 0.`
}

function stepIssue(step: FormulaStep) {
  if (!step.operator) return 'Choose an operator'
  if (step.factor == null || !Number.isFinite(Number(step.factor))) return 'Enter a valid factor'
  if (!step.parameter_type) return 'Choose a value source'
  if (step.parameter_type === 'USER_VALUE' && (step.user_value == null || !Number.isFinite(Number(step.user_value)))) {
    return 'Enter the fixed number (0 is valid)'
  }
  if (step.parameter_type === 'USER_LABEL' && !step.user_label) return 'Choose a proposal input label'
  if (step.parameter_type === 'RATE_SCALE' && !step.scale_id) return 'Choose a rate scale'
  if (step.parameter_type === 'CONTEXT_FIELD' && !step.context_key) return 'Choose a typed context field'
  if (step.parameter_type === 'REFERENCE_TABLE' && !step.reference_table_id) return 'Choose a reference table'
  return null
}

// ── Step Row Editor ───────────────────────────────────────────────────────────
function LegacyStepRow({
  step, index, scales, userLabels, onChange, onRemove, onMoveUp, onMoveDown, isFirst, isLast,
}: {
  step: FormulaStep; index: number; scales: AvailableScale[]
  userLabels: {label_key:string,label_name:string,data_type:string,default_value?:string,prefix?:string,suffix?:string}[]
  onChange: (i: number, s: FormulaStep) => void
  onRemove: (i: number) => void
  onMoveUp: (i: number) => void
  onMoveDown: (i: number) => void
  isFirst: boolean; isLast: boolean
}) {
  return (
    <div style={{
      display: 'grid', gridTemplateColumns: '60px 80px 80px 160px 1fr auto',
      gap: 8, alignItems: 'center', padding: '10px 0',
      borderBottom: '1px solid var(--alpha-05)',
    }}>
      {/* Seq No */}
      <div style={{ textAlign: 'center' }}>
        <Tag style={{
          fontFamily: 'var(--font-mono, monospace)', fontSize: 12,
          background: 'rgba(0,212,170,0.1)', borderColor: 'rgba(0,212,170,0.3)',
          color: '#00d4aa',
        }}>
          {step.seq_no}
        </Tag>
      </div>

      {/* Operator */}
      <Select
        value={step.operator}
        onChange={v => onChange(index, { ...step, operator: v })}
        size="small"
      >
        {OPERATORS.map(o => <Option key={o.value} value={o.value}>{o.label}</Option>)}
      </Select>

      {/* Factor */}
      <InputNumber
        value={step.factor}
        onChange={v => onChange(index, { ...step, factor: v ?? 1 })}
        size="small" step={0.001}
        style={{ width: '100%' }}
      />

      {/* Parameter Type */}
      <Select
        value={step.parameter_type}
        onChange={v => onChange(index, { ...step, parameter_type: v, user_value: null, scale_id: null })}
        size="small"
        style={{ width: '100%' }}
      >
        {PARAMETER_TYPES.map(p => <Option key={p.value} value={p.value}>{p.label}</Option>)}
      </Select>

      {/* Value/Scale/Label */}
      <div>
        {step.parameter_type === 'USER_VALUE' && (
          <InputNumber
            value={step.user_value ?? undefined}
            onChange={v => onChange(index, { ...step, user_value: v ?? null })}
            size="small" placeholder="e.g. 1000 (added/multiplied at this step)"
            style={{ width: '100%' }}
          />
        )}
        {step.parameter_type === 'USER_LABEL' && (
          <div style={{ display: 'flex', gap: 6 }}>
            <Select
              value={step.user_label ?? undefined}
              onChange={v => {
                const lbl = userLabels.find(l => l.label_key === v)
                onChange(index, {
                  ...step,
                  user_label:  v,
                  user_value:  lbl?.default_value ? parseFloat(lbl.default_value) : step.user_value,
                })
              }}
              size="small"
              placeholder="Select user label (e.g. rider_sa)…"
              style={{ flex: 2 }}
              showSearch
              optionFilterProp="label"
              notFoundContent={userLabels.length === 0
                ? <span style={{ fontSize: 11, color: '#6b7280' }}>No labels defined in System Config → User Labels</span>
                : "No match"}
              options={userLabels.map(l => ({
                value: l.label_key,
                label: `${l.label_name} (${l.label_key})`,
              }))}
            />
            <InputNumber
              value={step.user_value ?? undefined}
              onChange={v => onChange(index, { ...step, user_value: v ?? null })}
              size="small"
              placeholder="Default"
              style={{ flex: 1 }}
            />
          </div>
        )}
        {step.parameter_type === 'RATE_SCALE' && (
          <Select
            value={step.scale_id ?? undefined}
            onChange={v => onChange(index, { ...step, scale_id: v })}
            size="small" placeholder="Select mortality/debit scale…"
            style={{ width: '100%' }}
            showSearch
            optionFilterProp="label"
            notFoundContent={scales.length === 0 ? "No scales available" : "No match"}
            options={scales.map(s => ({
              value: s.id,
              label: `[${s.scale_type}] ${s.name}`,
            }))}
          />
        )}
        {!['USER_VALUE', 'USER_LABEL', 'RATE_SCALE'].includes(step.parameter_type ?? '') && (
          <Input
            value={step.description || ''}
            onChange={e => onChange(index, { ...step, description: e.target.value })}
            size="small" placeholder="Step description — e.g. Base premium rate lookup by age/term"
            style={{ width: '100%' }}
          />
        )}
      </div>

      {/* Actions */}
      <Space size={2}>
        <Button size="small" icon={<ArrowUpOutlined/>}   disabled={isFirst}  onClick={() => onMoveUp(index)}   type="text" style={{ color: '#6b7280' }}/>
        <Button size="small" icon={<ArrowDownOutlined/>} disabled={isLast}   onClick={() => onMoveDown(index)} type="text" style={{ color: '#6b7280' }}/>
        <Popconfirm title="Remove step?" onConfirm={() => onRemove(index)} okText="Remove">
          <Button size="small" icon={<DeleteOutlined/>} danger type="text"/>
        </Popconfirm>
      </Space>
    </div>
  )
}

// ── Friendlier step editor ─────────────────────────────────────────────────────
function StepRow({
  step, index, scales, userLabels, refTables, onChange, onRemove, onMoveUp, onMoveDown, isFirst, isLast,
}: {
  step: FormulaStep; index: number; scales: AvailableScale[]; userLabels: UserLabel[]
  refTables: any[]
  onChange: (i: number, s: FormulaStep) => void
  onRemove: (i: number) => void
  onMoveUp: (i: number) => void
  onMoveDown: (i: number) => void
  isFirst: boolean; isLast: boolean
}) {
  const selectedLabel = userLabels.find(l => l.label_key === step.user_label)
  const issue = stepIssue(step)

  const changeParameter = (parameter_type: string) => onChange(index, {
    ...step, parameter_type, user_value: null, user_label: null, context_key: null,
    reference_table_id: null, condition: null, scale_id: null,
  })

  return (
    <div style={{
      padding: '14px 16px', marginBottom: 10,
      background: 'var(--alpha-02)', border: `1px solid ${issue ? 'rgba(251,191,36,0.35)' : 'var(--alpha-07)'}`,
      borderRadius: 10,
    }}>
      <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 12 }}>
        <Tag style={{ fontFamily: 'var(--font-mono, monospace)', fontSize: 12,
          background: 'rgba(0,212,170,0.1)', borderColor: 'rgba(0,212,170,0.3)', color: '#00d4aa' }}>
          Step {index + 1}
        </Tag>
        <Input value={step.description || ''}
          onChange={e => onChange(index, { ...step, description: e.target.value })}
          size="small" placeholder="Describe this step, for example: Add 1% of sum assured" style={{ flex: 1 }} />
        <Tooltip title="Move step up"><Button size="small" icon={<ArrowUpOutlined/>} disabled={isFirst}
          onClick={() => onMoveUp(index)} type="text" style={{ color: '#6b7280' }} /></Tooltip>
        <Tooltip title="Move step down"><Button size="small" icon={<ArrowDownOutlined/>} disabled={isLast}
          onClick={() => onMoveDown(index)} type="text" style={{ color: '#6b7280' }} /></Tooltip>
        <Popconfirm title="Remove step?" onConfirm={() => onRemove(index)} okText="Remove">
          <Button size="small" icon={<DeleteOutlined/>} danger type="text" />
        </Popconfirm>
      </div>

      <div style={{ display: 'flex', flexWrap: 'wrap', gap: 10, alignItems: 'flex-end' }}>
        <div style={{ minWidth: 170, flex: '1 1 170px' }}>
          <div style={{ fontSize: 10, color: '#6b7280', marginBottom: 4, textTransform: 'uppercase' }}>Action</div>
          <Tooltip title={OPERATOR_HELP[step.operator]}>
            <Select value={step.operator} onChange={v => onChange(index, { ...step, operator: v })}
              size="small" style={{ width: '100%' }}>
              {OPERATORS.map(o => <Option key={o.value} value={o.value}>{o.label}</Option>)}
            </Select>
          </Tooltip>
        </div>
        <div style={{ minWidth: 120, flex: '0 1 135px' }}>
          <div style={{ fontSize: 10, color: '#6b7280', marginBottom: 4, textTransform: 'uppercase' }}>Factor</div>
          <InputNumber value={step.factor} onChange={v => onChange(index, { ...step, factor: v ?? 1 })}
            size="small" step={0.001} style={{ width: '100%' }} />
        </div>
        <div style={{ minWidth: 210, flex: '1 1 230px' }}>
          <div style={{ fontSize: 10, color: '#6b7280', marginBottom: 4, textTransform: 'uppercase' }}>
            Value source <Tooltip title="The value is multiplied by the factor before the action is applied."><InfoCircleOutlined style={{ marginLeft: 4 }} /></Tooltip>
          </div>
          <Select value={step.parameter_type ?? undefined} onChange={changeParameter} size="small"
            style={{ width: '100%' }} optionLabelProp="label">
            <OptGroup label="Configured inputs">
              {PARAMETER_TYPES.filter(p => p.group === 'Configured inputs').map(p => <Option key={p.value} value={p.value} label={p.label}>{p.label}</Option>)}
            </OptGroup>
            <OptGroup label="Application values">
              {PARAMETER_TYPES.filter(p => p.group === 'Application values').map(p => <Option key={p.value} value={p.value} label={p.label}>{p.label}</Option>)}
            </OptGroup>
            <OptGroup label="Calculation values">
              {PARAMETER_TYPES.filter(p => p.group === 'Calculation values').map(p => <Option key={p.value} value={p.value} label={p.label}>{p.label}</Option>)}
            </OptGroup>
          </Select>
        </div>
        <div style={{ minWidth: 230, flex: '2 1 280px' }}>
          <div style={{ fontSize: 10, color: '#6b7280', marginBottom: 4, textTransform: 'uppercase' }}>Value</div>
          {step.parameter_type === 'USER_VALUE' && (
            <InputNumber value={step.user_value ?? undefined}
              onChange={v => onChange(index, { ...step, user_value: v ?? null })}
              size="small" placeholder="Enter a number (0 is valid)" style={{ width: '100%' }} />
          )}
          {step.parameter_type === 'USER_LABEL' && (
            <div style={{ display: 'flex', gap: 6 }}>
              <Select value={step.user_label ?? undefined}
                onChange={v => {
                  const label = userLabels.find(l => l.label_key === v)
                  const rawDefault = label?.default_value
                  const defaultValue = rawDefault != null && rawDefault !== '' ? Number(rawDefault) : null
                  onChange(index, { ...step, user_label: v, user_value: defaultValue != null && Number.isFinite(defaultValue) ? defaultValue : null })
                }}
                size="small" placeholder="Choose proposal input" style={{ flex: 1 }} showSearch optionFilterProp="label"
                notFoundContent={userLabels.length === 0
                  ? <span style={{ fontSize: 11, color: '#6b7280' }}>Create labels in System Config → User Labels first</span>
                  : 'No match'}
                options={userLabels.map(l => ({ value: l.label_key, label: `${l.label_name} (${l.label_key})` }))} />
              <InputNumber value={step.user_value ?? undefined}
                onChange={v => onChange(index, { ...step, user_value: v ?? null })}
                size="small" placeholder="Default" style={{ width: 105 }} />
            </div>
          )}
          {step.parameter_type === 'RATE_SCALE' && (
            <Select value={step.scale_id ?? undefined} onChange={v => onChange(index, { ...step, scale_id: v })}
              size="small" placeholder="Choose premium rate scale" style={{ width: '100%' }} showSearch optionFilterProp="label"
              notFoundContent={scales.length === 0 ? 'No scales available' : 'No match'}
              options={scales.map(s => ({ value: s.id, label: `[${s.scale_type}] ${s.name}` }))} />
          )}
          {step.parameter_type === 'CONTEXT_FIELD' && (
            <Select
              value={step.context_key ?? undefined}
              onChange={v => onChange(index, { ...step, context_key: v })}
              size="small" placeholder="Select typed context field…"
              style={{ width: '100%' }} showSearch optionFilterProp="label"
              options={CONTEXT_FIELDS.map(f => ({
                value: f.key, label: `${f.label} · ${f.unit}`,
              }))}
            />
          )}
          {step.parameter_type === 'REFERENCE_TABLE' && (
            <div style={{ display: 'flex', gap: 6 }}>
              <Select
                value={step.reference_table_id ?? undefined}
                onChange={v => onChange(index, { ...step, reference_table_id: v })}
                size="small" placeholder="Select reference table"
                style={{ flex: 1 }} showSearch optionFilterProp="label"
                options={refTables.map(table => ({
                  value: table.id,
                  label: `${table.table_code} · ${table.table_name}`,
                }))}
              />
              <Input
                value={step.user_label || ''}
                onChange={e => onChange(index, { ...step, user_label: e.target.value })}
                size="small" placeholder="Lookup key, e.g. age" style={{ width: 150 }}
              />
            </div>
          )}
          {step.parameter_type === 'EMPLOYER_CODE' && (
            <div style={{ color: 'var(--slate-500)', fontSize: 11, padding: '5px 0' }}>
              Text lookup key — use this with a REFERENCE_TABLE EXACT match.
            </div>
          )}
          {!['USER_VALUE', 'USER_LABEL', 'RATE_SCALE', 'CONTEXT_FIELD', 'REFERENCE_TABLE', 'EMPLOYER_CODE'].includes(step.parameter_type ?? '') && (
            <div style={{ color: 'var(--slate-500)', fontSize: 11, padding: '5px 0' }}>
              {PARAMETER_TYPES.find(p => p.value === step.parameter_type)?.help || 'Select a value source'}
            </div>
          )}
        </div>
      </div>

      <div style={{ marginTop: 11, padding: '8px 10px', borderRadius: 7,
        background: 'rgba(96,165,250,0.06)', border: '1px solid rgba(96,165,250,0.14)',
        color: 'var(--slate-300)', fontSize: 11 }}>
        <span style={{ color: '#60a5fa', fontWeight: 600 }}>This step: </span>{stepSentence(step, userLabels)}
        {step.parameter_type === 'USER_LABEL' && selectedLabel?.description && (
          <span style={{ color: 'var(--slate-500)', marginLeft: 8 }}>· {selectedLabel.description}</span>
        )}
      </div>
      {issue && <div style={{ marginTop: 8, color: '#fbbf24', fontSize: 11 }}>⚠ {issue}</div>}
    </div>
  )
}

// ── Formula Editor Modal ──────────────────────────────────────────────────────
function FormulaModal({
  open, initial, productCode, onSave, onClose,
}: {
  open: boolean; initial: Formula | null; productCode: string
  onSave: () => void; onClose: () => void
}) {
  const [formula, setFormula] = useState<Formula>(
    initial || { formula_name: '', formula_type: 'BASE_PREMIUM', is_active: true, effective_date: new Date().toISOString().split('T')[0], steps: [] }
  )
  const [saving, setSaving]   = useState(false)
  const [scales, setScales]   = useState<AvailableScale[]>([])
  const [userLabels, setUserLabels] = useState<UserLabel[]>([])
  const [refTables, setRefTables] = useState<any[]>([])
  const [originalStepIds, setOriginalStepIds] = useState<string[]>([])
  const [directExpression, setDirectExpression] = useState('')
  const [directScaleId, setDirectScaleId] = useState<string | undefined>()
  const [directPreview, setDirectPreview] = useState<any>(null)
  const [directLoading, setDirectLoading] = useState(false)

  useEffect(() => {
    setFormula(initial || { formula_name: '', formula_type: 'BASE_PREMIUM', is_active: true, effective_date: new Date().toISOString().split('T')[0], steps: [] })
    setOriginalStepIds((initial?.steps || []).map(s => s.id).filter((id): id is string => Boolean(id)))
  }, [initial, open])

  // Load scales and system user labels every time modal opens
  useEffect(() => {
    if (!open) return
    Promise.all([
      api.get('/uw-scales/'),
      api.get('/system/user-labels/keys'),
      api.get('/formulas/reference-tables'),
    ]).then(([sRes, lRes, rRes]) => {
      setScales(Array.isArray(sRes.data) ? sRes.data : [])
      setUserLabels(Array.isArray(lRes.data) ? lRes.data : [])
      setRefTables(Array.isArray(rRes.data) ? rRes.data : [])
    }).catch(() => {})
  }, [open])

  const steps = formula.steps || []
  const directExpressionUsesRateScale = /rate[\s_-]+scale/i.test(directExpression)

  const previewDirectExpression = async () => {
    if (!directExpression.trim()) {
      message.warning('Enter a formula first')
      return
    }
    setDirectLoading(true)
    setDirectPreview(null)
    try {
      const { data } = await api.post('/formulas/parse', {
        expression: directExpression,
        formula_type: formula.formula_type,
        scale_id: directScaleId,
      })
      setDirectPreview(data)
      message.success(`Formula converted to ${data.steps?.length || 0} sentence step${data.steps?.length === 1 ? '' : 's'}. Click “Use converted steps” to add them to the builder.`)
    } catch (e: any) {
      message.error(e?.response?.data?.detail || 'Formula could not be converted')
    } finally { setDirectLoading(false) }
  }

  const applyDirectExpression = async () => {
    if (!directExpression.trim()) {
      message.warning('Enter a formula first')
      return
    }
    setDirectLoading(true)
    try {
      const { data } = await api.post('/formulas/parse', {
        expression: directExpression,
        formula_type: formula.formula_type,
        scale_id: directScaleId,
      })
      setFormula(f => ({ ...f, steps: data.steps || [] }))
      setDirectPreview(data)
      message.success('Formula converted to steps. Click Save Changes to persist it.')
      window.setTimeout(() => {
        document.getElementById('premium-formula-calculation-steps')?.scrollIntoView({ behavior: 'smooth', block: 'start' })
      }, 0)
    } catch (e: any) {
      message.error(e?.response?.data?.detail || 'Formula could not be converted')
    } finally { setDirectLoading(false) }
  }

  const applyTemplate = (kind: 'scale' | 'fixed' | 'percentage') => {
    const templates: Record<typeof kind, { name: string; description: string; steps: FormulaStep[] }> = {
      scale: {
        name: 'Rate per ₹1,000 × Sum Assured',
        description: 'Calculates premium from the selected rate scale and the sum assured.',
        steps: [
          { seq_no: 10, description: 'Start with the rate from the age/term scale', operator: '+', factor: 1, parameter_type: 'RATE_SCALE', user_value: null, user_label: null, scale_id: null },
          { seq_no: 20, description: 'Convert the sum assured into thousands', operator: '*', factor: 0.001, parameter_type: 'SUM_ASSURED', user_value: null, user_label: null, scale_id: null },
        ],
      },
      fixed: {
        name: 'Fixed rate per ₹1,000 × Sum Assured',
        description: 'Calculates premium from a fixed rate per ₹1,000 of sum assured.',
        steps: [
          { seq_no: 10, description: 'Start with the fixed premium rate per ₹1,000', operator: '+', factor: 1, parameter_type: 'USER_VALUE', user_value: 2.5, user_label: null, scale_id: null },
          { seq_no: 20, description: 'Convert the sum assured into thousands', operator: '*', factor: 0.001, parameter_type: 'SUM_ASSURED', user_value: null, user_label: null, scale_id: null },
        ],
      },
      percentage: {
        name: 'Percentage of Sum Assured',
        description: 'Calculates a percentage of the sum assured using a proposal input label.',
        steps: [
          { seq_no: 10, description: 'Start with the sum assured', operator: '+', factor: 1, parameter_type: 'SUM_ASSURED', user_value: null, user_label: null, scale_id: null },
          { seq_no: 20, description: 'Apply the proposal percentage to the sum assured', operator: '*', factor: 0.01, parameter_type: 'USER_LABEL', user_value: null, user_label: null, scale_id: null },
        ],
      },
    }
    const template = templates[kind]
    setFormula(f => ({ ...f,
      formula_name: f.formula_name || template.name,
      description: f.description || template.description,
      steps: template.steps,
    }))
  }

  const addStep = () => {
    const maxSeq = steps.length > 0 ? Math.max(...steps.map(s => s.seq_no)) : 0
    setFormula(f => ({
      ...f,
      steps: [...(f.steps || []), {
        seq_no:         maxSeq + 10,
        operator:       steps.length === 0 ? '+' : '*',
        factor:         1,
        parameter_type: steps.length === 0 ? 'USER_VALUE' : 'SUM_ASSURED',
        user_value:     steps.length === 0 ? 0 : null,
        user_label:     null,
        scale_id:       null,
      }],
    }))
  }

  const updateStep = (i: number, s: FormulaStep) => {
    const arr = [...steps]; arr[i] = s
    setFormula(f => ({ ...f, steps: arr }))
  }

  const removeStep = (i: number) => {
    setFormula(f => ({ ...f, steps: (f.steps || []).filter((_, idx) => idx !== i) }))
  }

  const moveUp = (i: number) => {
    if (i === 0) return
    const arr = [...steps]
    const tmp = arr[i - 1].seq_no; arr[i - 1].seq_no = arr[i].seq_no; arr[i].seq_no = tmp;
    [arr[i - 1], arr[i]] = [arr[i], arr[i - 1]]
    setFormula(f => ({ ...f, steps: arr }))
  }

  const moveDown = (i: number) => {
    if (i === steps.length - 1) return
    const arr = [...steps]
    const tmp = arr[i + 1].seq_no; arr[i + 1].seq_no = arr[i].seq_no; arr[i].seq_no = tmp;
    [arr[i + 1], arr[i]] = [arr[i], arr[i + 1]]
    setFormula(f => ({ ...f, steps: arr }))
  }

  const handleSave = async () => {
    if (!formula.formula_name.trim()) { message.error('Formula name required'); return }
    if (!steps.length) { message.error('Add at least one step'); return }
    const invalid = steps
      .map((step, index) => ({ index, issue: stepIssue(step) }))
      .filter(item => item.issue)
    if (invalid.length) {
      message.error(`Fix step ${invalid[0].index + 1}: ${invalid[0].issue}`)
      return
    }
    setSaving(true)
    try {
      let fid = formula.id
      if (fid) {
        await api.put(`/premium-formula/${productCode}/${fid}`, {
          formula_name: formula.formula_name, description: formula.description,
          formula_type: formula.formula_type, is_active: formula.is_active,
          effective_date: formula.effective_date, expiry_date: formula.expiry_date || null,
        })
      } else {
        const r = await api.post(`/premium-formula/${productCode}`, {
          formula_name: formula.formula_name, description: formula.description,
          formula_type: formula.formula_type, is_active: formula.is_active,
          effective_date: formula.effective_date, expiry_date: formula.expiry_date || null,
        })
        fid = r.data.formula_id
      }
      const currentIds = new Set(steps.map(step => step.id).filter((id): id is string => Boolean(id)))
      await Promise.all(originalStepIds
        .filter(id => !currentIds.has(id))
        .map(id => api.delete(`/premium-formula/${productCode}/${fid}/steps/${id}`)))
      // Save steps
      for (const step of steps) {
        await api.post(`/premium-formula/${productCode}/${fid}/steps`, {
          seq_no:         step.seq_no,
          description:    step.description || null,
          operator:       step.operator,
          factor:         step.factor,
          parameter_type: step.parameter_type,
          user_value:     step.user_value ?? null,
          user_label:     step.user_label ?? null,
          context_key:    step.context_key ?? null,
          scale_id:       step.scale_id ?? null,
          reference_table_id: step.reference_table_id ?? null,
          condition:      step.condition ?? null,
        })
      }
      message.success('Formula saved')
      onSave()
    } catch (e: any) {
      message.error(e?.response?.data?.detail || 'Save failed')
    } finally {
      setSaving(false)
    }
  }

  return (
    <Modal
      title={<span style={{ color: 'var(--slate-200)' }}>{formula.id ? 'Edit Formula' : 'Create Premium Formula'}</span>}
      open={open} onCancel={onClose} width={900} styles={MS}
      footer={[
        <Button key="c" onClick={onClose}>Cancel</Button>,
        <Button key="s" type="primary" icon={<SaveOutlined/>} loading={saving} onClick={handleSave}>
          {formula.id ? 'Save Changes' : 'Create Formula'}
        </Button>,
      ]}
    >
      <Alert
        showIcon
        icon={<BulbOutlined />}
        message="Build the formula as a sequence of plain-language steps"
        description={
          <span>
            Each step starts from the previous result. The selected value is multiplied by the factor first;
            for example, <b>Sum assured × 0.001</b> converts a rupee amount into thousands.
            <br />
            <b>% Percent of</b> uses a percentage of the running result. To add a percentage of sum assured,
            use <b>+ Add</b> with <b>Sum assured</b> and a factor such as <b>0.01</b>.
          </span>
        }
        style={{ marginTop: 16, marginBottom: 16, background: 'rgba(96,165,250,0.06)', borderColor: 'rgba(96,165,250,0.2)' }}
      />
      <div style={{ ...card, padding: '14px 16px', marginBottom: 16 }}>
        <div style={{ fontSize: 13, fontWeight: 600, color: 'var(--slate-200)', marginBottom: 6 }}>
          Optional: Enter formula directly
        </div>
        <div style={{ fontSize: 11, color: '#6b7280', marginBottom: 8 }}>
          This is an additional shortcut. The existing step builder below remains
          available. Example: <b style={{ fontFamily: 'var(--font-mono, monospace)' }}>.01 x sum assured</b>.
           Sequential formulas such as <b style={{ fontFamily: 'var(--font-mono, monospace)' }}>sum assured x rate scale - 5000</b>
           are converted into multiple steps; select the rate scale when prompted. A PREMIUM scale marked
           <b> RATE_PER_THOUSAND</b> automatically applies the ₹1,000 conversion in direct entry.
          Numeric proposal labels can be entered by key, such as <b style={{ fontFamily: 'var(--font-mono, monospace)' }}>rider_sa x .01</b>.
          Reference tables, employer-code lookups, and conditions remain in the step builder.
          Applying the expression only fills the steps; use <b>Save Changes</b> to save it.
        </div>
        <TextArea value={directExpression} onChange={e => setDirectExpression(e.target.value)}
          rows={2} placeholder="e.g. .01 x sum assured + annual salary x .02" />
        {userLabels.length > 0 && (
          <div style={{ color: '#6b7280', fontSize: 11, marginTop: 6 }}>
            Numeric proposal labels: {userLabels.map(label => label.label_key).join(', ')}
          </div>
        )}
        {directExpressionUsesRateScale && (
          <Select showSearch optionFilterProp="label" allowClear
            value={directScaleId} onChange={setDirectScaleId}
            placeholder="Select the rate scale used by this formula"
            style={{ width: '100%', marginTop: 8 }}>
            {scales.map(scale => (
              <Option key={scale.id} value={scale.id} label={scale.name}>
                 {scale.name} <span style={{ color: '#6b7280', fontSize: 11 }}>· {scale.scale_type}{scale.premium_output_type ? ` · ${scale.premium_output_type}` : ''}</span>
              </Option>
            ))}
          </Select>
        )}
        <Space style={{ marginTop: 8 }}>
          <Button onClick={previewDirectExpression} loading={directLoading}>Convert to sentences</Button>
          <Button type="primary" onClick={applyDirectExpression} loading={directLoading}
            disabled={!directExpression.trim()}>Use converted steps</Button>
        </Space>
        {directPreview && (
          <Alert
            type="success"
            showIcon
            style={{ marginTop: 10 }}
            message={`Preview ready — ${directPreview.steps?.length || 0} generated step${directPreview.steps?.length === 1 ? '' : 's'}`}
            description={
              <>
                <div style={{ fontFamily: 'var(--font-mono, monospace)', color: 'var(--slate-300)', marginBottom: 5 }}>
                  {directPreview.sentence}
                </div>
                <div style={{ color: '#6b7280' }}>
                  {directPreview.steps?.map((step: any) => step.description).join(' · ')}
                </div>
                <div style={{ marginTop: 6, color: '#166534' }}>
                  Click <b>Use converted steps</b> to place these steps in the calculation-step builder, then click <b>Save Changes</b>.
                </div>
              </>
            }
          />
        )}
      </div>
      {/* Header */}
      <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 12, marginTop: 16, marginBottom: 20 }}>
        <div style={{ gridColumn: '1 / -1' }}>
          <div style={{ fontSize: 11, color: '#6b7280', marginBottom: 4, textTransform: 'uppercase' }}>Formula Name *</div>
          <Input value={formula.formula_name} onChange={e => setFormula(f => ({ ...f, formula_name: e.target.value }))}
            placeholder="e.g. Term Plan Base Premium" />
        </div>
        <div style={{ gridColumn: '1 / -1' }}>
          <div style={{ fontSize: 11, color: '#6b7280', marginBottom: 4, textTransform: 'uppercase' }}>Description</div>
          <TextArea value={formula.description || ''} onChange={e => setFormula(f => ({ ...f, description: e.target.value }))}
            rows={2} placeholder="Brief description of this formula…" />
        </div>
        <div>
          <div style={{ fontSize: 11, color: '#6b7280', marginBottom: 4, textTransform: 'uppercase' }}>Formula Type *</div>
          <Select value={formula.formula_type} onChange={v => setFormula(f => ({ ...f, formula_type: v }))} style={{ width: '100%' }} placeholder="Select formula type…">
            {FORMULA_TYPES.map(t => <Option key={t.value} value={t.value}>{t.label}</Option>)}
          </Select>
        </div>
        <div>
          <div style={{ fontSize: 11, color: '#6b7280', marginBottom: 4, textTransform: 'uppercase' }}>Effective Date</div>
          <Input type="date" value={formula.effective_date}
            onChange={e => setFormula(f => ({ ...f, effective_date: e.target.value }))} />
        </div>
        <div>
          <div style={{ fontSize: 11, color: '#6b7280', marginBottom: 4, textTransform: 'uppercase' }}>Expiry Date <span style={{ color:'#4b5563' }}>(blank = open)</span></div>
          <Input type="date" value={formula.expiry_date || ''}
            onChange={e => setFormula(f => ({ ...f, expiry_date: e.target.value || undefined }))} />
        </div>
        <div style={{ display: 'flex', alignItems: 'center', gap: 10, marginTop: 8 }}>
          <Switch checked={formula.is_active} onChange={v => setFormula(f => ({ ...f, is_active: v }))}
            checkedChildren="Active" unCheckedChildren="Inactive" />
        </div>
      </div>

      {/* Steps */}
      <Divider style={{ borderColor: 'var(--alpha-07)' }} />
      <div id="premium-formula-calculation-steps" style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 12, scrollMarginTop: 16 }}>
        <div>
          <div style={{ fontSize: 13, fontWeight: 600, color: 'var(--slate-200)' }}>Calculation Steps</div>
          <div style={{ fontSize: 11, color: 'var(--slate-500)', marginTop: 3 }}>Read each card as: action + factor + value source.</div>
        </div>
        <Space>
          {steps.length === 0 && (
            <Select size="small" placeholder="Start from a template" style={{ width: 245 }} onChange={applyTemplate}>
              <Option value="scale">Rate scale × sum assured</Option>
              <Option value="fixed">Fixed rate × sum assured</Option>
              <Option value="percentage">Percentage of sum assured</Option>
            </Select>
          )}
          <Button icon={<PlusOutlined/>} type="primary" size="small" onClick={addStep}>Add Step</Button>
        </Space>
      </div>

      {steps.length === 0 ? (
        <div style={{ padding: '18px 16px', border: '1px dashed var(--alpha-12)', borderRadius: 10, color: 'var(--slate-500)', fontSize: 12 }}>
          Choose a starter template or click <b style={{ color: 'var(--slate-300)' }}>Add Step</b> to build a custom formula.
        </div>
      ) : steps.map((s, i) => (
        <StepRow
          key={i} step={s} index={i} scales={scales} userLabels={userLabels} refTables={refTables}
          onChange={updateStep} onRemove={removeStep}
          onMoveUp={moveUp} onMoveDown={moveDown}
          isFirst={i === 0} isLast={i === steps.length - 1}
        />
      ))}

      {/* Formula preview */}
      {steps.length > 0 && (
        <div style={{ marginTop: 16, padding: '10px 14px', background: 'rgba(0,212,170,0.05)',
          border: '1px solid rgba(0,212,170,0.15)', borderRadius: 6 }}>
          <div style={{ fontSize: 10, color: '#00d4aa', textTransform: 'uppercase', letterSpacing: '0.08em', marginBottom: 6 }}>
            Formula Preview
          </div>
          <div style={{ fontSize: 12, color: 'var(--slate-300)', marginBottom: 10 }}>
            {steps.map((s, i) => <div key={i} style={{ marginTop: i ? 5 : 0 }}>
              <b style={{ color: '#fbbf24' }}>Step {i + 1}:</b> {stepSentence(s, userLabels)}
            </div>)}
          </div>
          <div style={{ fontFamily: 'var(--font-mono, monospace)', fontSize: 11, color: 'var(--slate-400)', borderTop: '1px solid rgba(0,212,170,0.12)', paddingTop: 9 }}>
            result = 0{'\n'}
            {steps.map((s, i) => (
              <div key={i} style={{ marginTop: 2 }}>
                <span style={{ color: '#fbbf24' }}>step {s.seq_no}</span>
                {': result = result '}
                <span style={{ color: '#60a5fa' }}>{s.operator}</span>
                {' ('}
                <span style={{ color: '#a78bfa' }}>{s.factor}</span>
                {' × '}
                <span style={{ color: '#00d4aa' }}>
                  {!s.parameter_type ? '' :
                   s.parameter_type === 'USER_VALUE' ? (s.user_value ?? '?') :
                   s.parameter_type === 'USER_LABEL' ? `input["${s.user_label || '?'}"] (default: ${s.user_value ?? '?'})` :
                   s.parameter_type === 'RATE_SCALE'  ? `scale[${s.scale_id?.slice(0,8) ?? '?'}]` :
                   s.parameter_type === 'CONTEXT_FIELD' ? `context[${s.context_key || '?'}]` :
                   s.parameter_type}
                </span>
                {')'}
              </div>
            ))}
          </div>
        </div>
      )}
    </Modal>
  )
}

// ── Test Calculator Modal ─────────────────────────────────────────────────────
function TestCalcModal({ open, productCode, onClose }: { open: boolean; productCode: string; onClose: () => void }) {
  const [form] = Form.useForm()
  const [result, setResult] = useState<any>(null)
  const [loading, setLoading] = useState(false)
  const [userLabels, setUserLabels] = useState<UserLabel[]>([])

  useEffect(() => {
    if (!open) return
    setResult(null)
    form.resetFields()
    api.get(`/products/${productCode}/formula-labels`).then(({ data }) => {
      const labels = Array.isArray(data) ? data : []
      setUserLabels(labels)
      const defaults: Record<string, number> = {}
      labels.forEach((label: UserLabel) => {
        if (label.default_value != null && label.default_value !== '') {
          const value = Number(label.default_value)
          if (Number.isFinite(value)) defaults[label.label_key] = value
        }
      })
      if (Object.keys(defaults).length) form.setFieldsValue(defaults)
    }).catch(() => setUserLabels([]))
  }, [open, productCode, form])

  const run = async () => {
    let v: Record<string, any>
    try {
      v = await form.validateFields()
    } catch {
      message.warning('Complete the highlighted formula inputs before calculating')
      return
    }
    setLoading(true)
    try {
      const r = await api.post(`/premium-formula/${productCode}/calculate`, v)
      setResult(r.data)
    } catch (e: any) {
      message.error(e?.response?.data?.detail || 'Calculation failed')
    } finally {
      setLoading(false) }
  }

  const fmt = (n: number | null | undefined) => n == null
    ? '—'
    : `₹${n.toLocaleString('en-IN', { minimumFractionDigits: 2 })}`
  const isBenefit = result?.formula_type === 'BENEFIT'

  return (
    <Modal title={<span style={{ color: 'var(--slate-200)' }}>Test Product Formula</span>}
      open={open} onCancel={onClose} width={720} styles={MS}
      footer={[
        <Button key="c" onClick={onClose}>Close</Button>,
        <Button key="r" type="primary" icon={<PlayCircleOutlined/>} loading={loading} onClick={run}>
          Calculate
        </Button>,
      ]}
    >
      <Form form={form} layout="vertical" initialValues={{
        age: 35, gender: 'M', face_amount: 5000000, tobacco_status: 'NEVER',
        coverage_term_yrs: 20, mode: 'ANNUAL', net_debit_points: 0, risk_class: 'STANDARD',
        formula_type: 'BASE_PREMIUM',
      }} style={{ marginTop: 16 }}>
        <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr 1fr', gap: 12 }}>
          <Form.Item name="age" label={<span style={{ color: 'var(--slate-400)', fontSize: 11 }}>AGE</span>}>
            <InputNumber style={{ width: '100%' }} min={1} max={99} />
          </Form.Item>
          <Form.Item name="gender" label={<span style={{ color: 'var(--slate-400)', fontSize: 11 }}>GENDER</span>}>
            <Select>
              <Option value="M">Male</Option>
              <Option value="F">Female</Option>
            </Select>
          </Form.Item>
          <Form.Item name="tobacco_status" label={<span style={{ color: 'var(--slate-400)', fontSize: 11 }}>TOBACCO</span>}>
            <Select>
              <Option value="NEVER">Non-Smoker</Option>
              <Option value="SMOKER">Smoker</Option>
            </Select>
          </Form.Item>
          <Form.Item name="face_amount" label={<span style={{ color: 'var(--slate-400)', fontSize: 11 }}>FACE AMOUNT (₹)</span>}>
            <InputNumber style={{ width: '100%' }} step={100000} formatter={v => `₹${v}`.replace(/\B(?=(\d{3})+(?!\d))/g, ',')} />
          </Form.Item>
          <Form.Item name="annual_salary" label={<span style={{ color: 'var(--slate-400)', fontSize: 11 }}>ANNUAL SALARY (₹)</span>}>
            <InputNumber style={{ width: '100%' }} step={10000} />
          </Form.Item>
          <Form.Item name="scheme_member_count" label={<span style={{ color: 'var(--slate-400)', fontSize: 11 }}>SCHEME MEMBERS</span>}>
            <InputNumber style={{ width: '100%' }} min={0} />
          </Form.Item>
          <Form.Item name="coverage_term_yrs" label={<span style={{ color: 'var(--slate-400)', fontSize: 11 }}>TERM (YEARS)</span>}>
            <InputNumber style={{ width: '100%' }} min={1} max={99} />
          </Form.Item>
          <Form.Item name="mode" label={<span style={{ color: 'var(--slate-400)', fontSize: 11 }}>PAYMENT MODE</span>}>
            <Select>
              <Option value="ANNUAL">Annual</Option>
              <Option value="HALF_YEARLY">Half-Yearly</Option>
              <Option value="QUARTERLY">Quarterly</Option>
              <Option value="MONTHLY">Monthly</Option>
            </Select>
          </Form.Item>
          <Form.Item name="net_debit_points" label={<span style={{ color: 'var(--slate-400)', fontSize: 11 }}>DEBIT POINTS</span>}>
            <InputNumber style={{ width: '100%' }} min={0} />
          </Form.Item>
          <Form.Item name="risk_class" label={<span style={{ color: 'var(--slate-400)', fontSize: 11 }}>RISK CLASS</span>}>
            <Select>
              <Option value="PREFERRED">Preferred</Option>
              <Option value="STANDARD">Standard</Option>
              <Option value="SUBSTANDARD">Substandard</Option>
            </Select>
          </Form.Item>
          <Form.Item name="formula_type" label={<span style={{ color: 'var(--slate-400)', fontSize: 11 }}>FORMULA TYPE</span>}>
            <Select>
              {FORMULA_TYPES.map(t => <Option key={t.value} value={t.value}>{t.label}</Option>)}
            </Select>
          </Form.Item>
        </div>
        {userLabels.length > 0 && (
          <div style={{ marginTop: 14, padding: '12px 14px', background: 'rgba(167,139,250,0.06)', border: '1px solid rgba(167,139,250,0.18)', borderRadius: 8 }}>
            <div style={{ fontSize: 11, color: '#c4b5fd', fontWeight: 700, textTransform: 'uppercase', letterSpacing: '0.08em', marginBottom: 4 }}>
              Formula-specific inputs
            </div>
            <div style={{ fontSize: 11, color: 'var(--slate-500)', marginBottom: 10 }}>
              These values are passed into USER_LABEL steps. Enter 0 when the input does not apply.
            </div>
            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 12 }}>
              {userLabels.map(label => {
                const hasDefault = label.default_value != null && label.default_value !== ''
                return (
                  <Form.Item key={label.label_key} name={label.label_key}
                    label={<span style={{ color: 'var(--slate-300)', fontSize: 11 }}>{label.label_name}</span>}
                    extra={label.description || `${label.label_key}${hasDefault ? ` · default ${label.default_value}` : ''}`}
                    rules={hasDefault ? undefined : [{ required: true, message: 'Enter a value, including 0 if applicable' }]}
                    style={{ marginBottom: 4 }}>
                    <InputNumber min={0} step={label.data_type === 'PERCENTAGE' ? 0.1 : 1}
                      placeholder="0" style={{ width: '100%' }} addonAfter={label.suffix || undefined} />
                  </Form.Item>
                )
              })}
            </div>
          </div>
        )}
      </Form>

      {result && (
        <div style={{ marginTop: 16 }}>
          {result.error ? (
            <div style={{ color: '#ef4444', padding: '10px 14px', background: 'rgba(239,68,68,0.1)', borderRadius: 6 }}>
              ❌ {result.error}
            </div>
          ) : (
            <>
              {/* Summary */}
              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(4, 1fr)', gap: 8, marginBottom: 16 }}>
                {(isBenefit ? [
                  { label: 'Calculated Benefit', value: fmt(result.benefit_amount), color: '#00d4aa' },
                  { label: 'Base Result',         value: fmt(result.base_result),     color: '#60a5fa' },
                  { label: 'Formula Type',        value: result.formula_type,         color: '#fbbf24' },
                ] : [
                  { label: 'Annual Premium',     value: fmt(result.annual_premium),    color: '#00d4aa' },
                  { label: 'Modal Premium',       value: fmt(result.modal_premium),     color: '#60a5fa' },
                  { label: 'Total First Year',    value: fmt(result.total_first_year),  color: '#fbbf24' },
                  { label: 'Total Renewal',       value: fmt(result.total_renewal),     color: '#a78bfa' },
                ]).map(m => (
                  <div key={m.label} style={{ padding: '12px 14px', background: 'var(--alpha-03)',
                    border: '1px solid var(--alpha-07)', borderRadius: 8, textAlign: 'center' }}>
                    <div style={{ fontSize: 10, color: '#6b7280', textTransform: 'uppercase', marginBottom: 4 }}>{m.label}</div>
                    <div style={{ fontSize: 15, fontWeight: 700, color: m.color, fontFamily: 'var(--font-mono, monospace)' }}>{m.value}</div>
                  </div>
                ))}
              </div>

              {/* All modes */}
              {result.all_modes && (
                <div style={{ marginBottom: 16 }}>
                  <div style={secTitle}>All Payment Modes</div>
                  <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr 1fr 1fr', gap: 8 }}>
                    {Object.entries(result.all_modes).map(([mode, m]: [string, any]) => (
                      <div key={mode} style={{ padding: '10px 12px', background: 'var(--alpha-02)',
                        border: '1px solid var(--alpha-06)', borderRadius: 6 }}>
                        <div style={{ fontSize: 10, color: '#6b7280', textTransform: 'uppercase', marginBottom: 6 }}>{mode.replace('_',' ')}</div>
                        <div style={{ fontSize: 12, color: 'var(--slate-200)', fontFamily: 'var(--font-mono,monospace)' }}>{fmt(m.modal_premium)}</div>
                        <div style={{ fontSize: 10, color: '#6b7280', marginTop: 2 }}>FY: {fmt(m.total_first_year)}</div>
                        <div style={{ fontSize: 10, color: '#6b7280' }}>Renewal: {fmt(m.total_renewal)}</div>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {/* Steps breakdown */}
              {result.steps_executed?.length > 0 && (
                <div>
                  <div style={secTitle}>Calculation Steps</div>
                  {result.steps_executed.map((s: any, i: number) => (
                    <div key={i} style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center',
                      padding: '6px 10px', borderBottom: '1px solid var(--alpha-04)', fontSize: 12 }}>
                      <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                        <Tag style={{ fontFamily: 'var(--font-mono,monospace)', fontSize: 10,
                          background: 'rgba(0,212,170,0.1)', borderColor: 'rgba(0,212,170,0.2)', color: '#00d4aa' }}>
                          {s.seq_no}
                        </Tag>
                        <span style={{ color: 'var(--slate-400)' }}>{s.description}</span>
                        <span style={{ color: '#60a5fa' }}>{s.operator}</span>
                        <span style={{ color: '#a78bfa' }}>{s.factor} × {s.operand?.toLocaleString('en-IN', { maximumFractionDigits: 4 })}</span>
                      </div>
                      <span style={{ color: '#00d4aa', fontFamily: 'var(--font-mono,monospace)', fontWeight: 600 }}>
                        = {s.result?.toLocaleString('en-IN', { maximumFractionDigits: 4 })}
                      </span>
                    </div>
                  ))}
                </div>
              )}
            </>
          )}
        </div>
      )}
    </Modal>
  )
}

// ══════════════════════════════════════════════════════════════════════════════
// MAIN TAB COMPONENT
// ══════════════════════════════════════════════════════════════════════════════
export default function PremiumFormulaTab({ code }: { code: string }) {
  const [formulas, setFormulas]     = useState<Formula[]>([])
  const [scales, setScales]         = useState<AvailableScale[]>([])
  const [loading, setLoading]       = useState(true)
  const [modalOpen, setModalOpen]   = useState(false)
  const [editing, setEditing]       = useState<Formula | null>(null)
  const [testOpen, setTestOpen]     = useState(false)
  const [activeTab, setActiveTab]   = useState('formulas')

  const load = async () => {
    setLoading(true)
    try {
      const [fRes, sRes] = await Promise.all([
        api.get(`/premium-formula/${code}`),
        api.get('/uw-scales/'),
      ])
      setFormulas(Array.isArray(fRes.data) ? fRes.data : [])
      setScales(Array.isArray(sRes.data) ? sRes.data : [])
    } catch { message.error('Failed to load premium formulas') }
    finally { setLoading(false) }
  }

  useEffect(() => { if (code) load() }, [code])

  const openEdit = async (id: string) => {
    try {
      const r = await api.get(`/premium-formula/${code}/${id}`)
      setEditing(r.data)
      setModalOpen(true)
    } catch { message.error('Failed to load formula') }
  }

  const handleDelete = async (id: string, name: string) => {
    try {
      await api.delete(`/premium-formula/${code}/${id}`)
      message.success(`Deleted: ${name}`)
      load()
    } catch (e: any) { message.error(e?.response?.data?.detail || 'Delete failed') }
  }





  const formulaCols = [
    {
      title: Titled('Formula Name', 'formula_name'), dataIndex: 'formula_name',
      render: (v: string, r: Formula) => (
        <div>
          <div style={{ fontWeight: 600, color: 'var(--slate-200)', fontSize: 13 }}>{v}</div>
          {r.description && <div style={{ fontSize: 11, color: '#6b7280', marginTop: 2 }}>{r.description}</div>}
        </div>
      ),
    },
    {
      title: Titled('Type', 'formula_type'), dataIndex: 'formula_type', width: 160,
      render: (v: string) => {
        const t = FORMULA_TYPES.find(x => x.value === v)
        return <Tag color={t?.color || 'default'} style={{ fontSize: 11, fontWeight: 600 }}>{t?.label || v}</Tag>
      },
    },
    { title: Titled('Steps', 'step_count'), dataIndex: 'step_count', width: 70,
      render: (v: number) => <span style={{ color: '#00d4aa', fontFamily: 'var(--font-mono,monospace)', fontWeight: 600 }}>{v ?? 0}</span> },
    { title: Titled('Effective', 'effective_date'), dataIndex: 'effective_date', width: 110,
      render: (v: string) => <span style={{ fontSize: 11, color: 'var(--slate-400)' }}>{v}</span> },
    { title: Titled('Status', 'is_active'), dataIndex: 'is_active', width: 90,
      render: (v: boolean) => <Tag color={v ? 'success' : 'default'}>{v ? 'Active' : 'Inactive'}</Tag> },
    {
      title: '', width: 120,
      render: (_: any, r: Formula) => (
        <Space size={4}>
          <Button size="small" icon={<EditOutlined/>} onClick={() => openEdit(r.id!)}
            style={{ borderColor: 'rgba(0,212,170,0.25)', color: '#00d4aa' }}>Edit</Button>
          <Popconfirm title={`Delete "${r.formula_name}"?`}
            onConfirm={() => handleDelete(r.id!, r.formula_name)} okText="Delete">
            <Button size="small" danger icon={<DeleteOutlined/>}/>
          </Popconfirm>
        </Space>
      ),
    },
  ]

  return (
    <div>
      <Tabs activeKey={activeTab} onChange={setActiveTab} size="small"
        tabBarStyle={{ borderBottom: '1px solid var(--alpha-07)', marginBottom: 20 }}
        items={[
          {
            key: 'formulas',
            label: '📐 Formulas',
            children: (
              <div>
                <div style={{ fontSize: 13, color: '#6b7280', marginBottom: 16 }}>
                   Build a transparent, sequential premium or benefit formula for this product. Use a starter template for
                   common calculations, then adjust each step using plain-language cards.
                </div>
                <div style={{ display: 'grid', gridTemplateColumns: 'repeat(3, 1fr)', gap: 10, marginBottom: 16 }}>
                  {[
                    { title: '1. Choose an action', text: 'Add, subtract, multiply, divide, or apply a percentage.', color: '#60a5fa' },
                    { title: '2. Choose a value', text: 'Use sum assured, a scale, a fixed number, or a proposal input.', color: '#a78bfa' },
                    { title: '3. Test before saving', text: 'Run sample cases and inspect every calculation step.', color: '#00d4aa' },
                  ].map(item => (
                    <div key={item.title} style={{ padding: '11px 12px', borderRadius: 8, background: 'var(--alpha-02)', border: '1px solid var(--alpha-07)' }}>
                      <div style={{ fontSize: 11, color: item.color, fontWeight: 700, marginBottom: 4 }}>{item.title}</div>
                      <div style={{ fontSize: 11, color: 'var(--slate-500)', lineHeight: 1.45 }}>{item.text}</div>
                    </div>
                  ))}
                </div>
                <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 16 }}>
                  <Button icon={<PlayCircleOutlined/>} onClick={() => setTestOpen(true)}
                    style={{ borderColor: 'rgba(0,212,170,0.3)', color: '#00d4aa' }}>
                    Test Calculator
                  </Button>
                  <Button type="primary" icon={<PlusOutlined/>}
                    onClick={() => { setEditing(null); setModalOpen(true) }}>
                    New Formula
                  </Button>
                </div>

                {loading
                  ? <div style={{ textAlign: 'center', padding: 40 }}><Spin size="large"/></div>
                  : formulas.length === 0
                    ? <div style={{ ...card, borderColor: 'rgba(0,212,170,0.2)', background: 'rgba(0,212,170,0.04)' }}>
                        <div style={{ fontSize: 13, color: 'var(--slate-400)' }}>
                           ℹ No product formulas configured for <strong style={{ color: '#00d4aa' }}>{code}</strong>.
                           Create a BENEFIT formula for derived group-life amounts or a BASE_PREMIUM formula for pricing.
                        </div>
                        <div style={{ marginTop: 12 }}>
                          <Button type="primary" icon={<PlusOutlined/>}
                            onClick={() => { setEditing(null); setModalOpen(true) }}>
                            Create First Formula
                          </Button>
                        </div>
                      </div>
                    : <Table dataSource={formulas} columns={formulaCols} rowKey="id"
                        size="small" pagination={false}/>
                }
              </div>
            ),
          },
          {
            key: 'gst-modal',
            label: '💰 GST & Modal Factors',
            children: (
              <div style={{ padding: '8px 0' }}>
                <GSTModalConfigTab productCode={code} />
              </div>
            ),
          },
        ]}
      />

      <FormulaModal
        open={modalOpen} initial={editing} productCode={code}
        onSave={() => { setModalOpen(false); setEditing(null); load() }}
        onClose={() => { setModalOpen(false); setEditing(null) }}
      />

      <TestCalcModal open={testOpen} productCode={code} onClose={() => setTestOpen(false)} />
    </div>
  )
}
