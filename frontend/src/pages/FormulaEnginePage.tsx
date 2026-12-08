// ══════════════════════════════════════════════════════════════════════════
// FormulaEnginePage.tsx — System-level Business Formula Engine (V025)
//
// The generalized formula engine: formulas live at tenant level
// (product_code NULL = shared system formula, non-NULL = product override)
// and are keyed by formula_type — PREMIUM / BASE_PREMIUM / BENEFIT /
// SUBSTANDARD_LOADING / FLAT_EXTRA / GST / FCL / SAR / MEDICAL / FINANCIAL /
// DECISION.
//
// FCL formulas (Free Cover Limits) use reference tables for BAND/EXACT
// lookups (age scales, salary multiples, member-count scales, employer tables).
// ══════════════════════════════════════════════════════════════════════════
import { useEffect, useState } from 'react'
import dayjs from 'dayjs'
import {
  Table, Button, Modal, Form, Input, Select, InputNumber,
  message, Tag, Space, Tabs, Card, Typography, Popconfirm,
  DatePicker, Switch,
} from 'antd'
import { PlusOutlined, ReloadOutlined, DeleteOutlined, EditOutlined } from '@ant-design/icons'
import { formulaAPI } from '../api/client'
import { Titled } from '../components/ColHint'
import {
  AUTO_PARAMETER_CODES,
  CONTEXT_FIELDS,
  FORMULA_TYPE_CODES,
  FORMULA_PARAMETERS,
  LOOKUP_FIELDS,
} from '../utils/formulaRegistry'

const { Option } = Select

const FORMULA_TYPES = FORMULA_TYPE_CODES
const OPERATORS = [
  { value: '+', label: '+ Add' }, { value: '-', label: '− Subtract' },
  { value: '*', label: '× Times' }, { value: '/', label: '÷ Divide' },
  { value: '%', label: '% Percent' },   // running result *= operand/100
  { value: '>=', label: '≥ GTE' }, { value: '<=', label: '≤ LTE' },
  { value: '>', label: '> GT' }, { value: '<', label: '< LT' },
  { value: '!=', label: '≠ NEQ' }, { value: '==', label: '= EQ' },
  { value: 'IF', label: 'IF (branch)' }, { value: 'ELSE', label: 'ELSE' },
  { value: 'ENDIF', label: 'ENDIF' }, { value: 'GOTO', label: 'GOTO (jump)' },
]
const OP_META: Record<string, { label: string; color: string }> = {
  '+': { label: '+ Add',      color: 'blue' },
  '-': { label: '− Subtract', color: 'blue' },
  '*': { label: '× Times',    color: 'green' },
  '/': { label: '÷ Divide',   color: 'green' },
  '%': { label: '% Percent',  color: 'orange' },
  '>=': { label: '≥ GTE',     color: 'geekblue' },
  '<=': { label: '≤ LTE',     color: 'geekblue' },
  '>':  { label: '> GT',      color: 'geekblue' },
  '<':  { label: '< LT',      color: 'geekblue' },
  '!=': { label: '≠ NEQ',     color: 'geekblue' },
  '==': { label: '= EQ',      color: 'geekblue' },
  IF:   { label: 'IF',    color: 'volcano' },
  ELSE: { label: 'ELSE',  color: 'purple' },
  ENDIF:{ label: 'ENDIF', color: 'cyan' },
  GOTO: { label: 'GOTO',  color: 'magenta' },
}
const COMPARE_OPS = [
  { value: 'EQ', label: '= equals' }, { value: 'NEQ', label: '≠ not equal' },
  { value: 'GT', label: '> greater' }, { value: 'GTE', label: '≥ greater/equal' },
  { value: 'LT', label: '< less' }, { value: 'LTE', label: '≤ less/equal' },
  { value: 'BETWEEN', label: 'between' },
  { value: 'IN', label: 'in' }, { value: 'NOT_IN', label: 'not in' },
  { value: 'CONTAINS_ANY', label: 'contains' }, { value: 'NOT_CONTAINS_ANY', label: 'not contains' },
  { value: 'STARTS_WITH', label: 'starts with' }, { value: 'ENDS_WITH', label: 'ends with' },
]
// Condition clause builder constants
const STRUCTURAL_OPS = new Set(['IF', 'ELSE', 'ENDIF'])
// Built-in parameters resolved automatically from the applicant/benefit.
const AUTO_PARAMS = AUTO_PARAMETER_CODES

const card = {
  background: 'var(--alpha-03)', border: '1px solid var(--alpha-08)',
  borderRadius: 10, padding: '14px 16px', marginBottom: 16,
}
const mono: React.CSSProperties = { fontFamily: 'var(--font-mono)', fontSize: 11 }
const TYPE_COLOR: Record<string, string> = {
  BASE_PREMIUM: 'cyan', SUBSTANDARD_LOADING: 'gold', FLAT_EXTRA: 'orange',
  GST: 'purple', PREMIUM: 'blue', BENEFIT: 'cyan', FCL: 'green', SAR: 'geekblue',
  MEDICAL: 'red', FINANCIAL: 'magenta', DECISION: 'volcano',
}

// ─────────────────────────── Condition helpers (Phase B) ───────────
const OP_TEXT: Record<string, string> = {
  EQ: '=', NEQ: '≠', GT: '>', GTE: '≥', LT: '<', LTE: '≤',
  IN: '∈', NOT_IN: '∉', CONTAINS_ANY: '⊃', NOT_CONTAINS_ANY: '⊄',
  STARTS_WITH: '⌈', ENDS_WITH: '⌋',
}
// Render a condition tree as a short human string (for the step table).
function conditionText(c: any): string {
  if (!c || !Array.isArray(c.clauses) || !c.clauses.length) return '—'
  const join = c.logic === 'OR' ? ' OR ' : ' AND '
  const body = c.clauses.map((cl: any) => {
    if (cl.clauses) return `(${conditionText(cl)})`
    if (cl.op === 'BETWEEN') return `${cl.field} ${cl.min}–${cl.max}`
    return `${cl.field} ${OP_TEXT[cl.op] || cl.op} ${cl.value}`
  }).join(join)
  return (c.negate ? 'NOT ' : '') + body
}

function ConditionBuilder({ value, onChange, depth = 0 }: any) {
  const cond: any = value && value.clauses ? value : { logic: 'AND', negate: false, clauses: [] }
  const set = (patch: any) => onChange({ ...cond, ...patch })
  const updateClause = (i: number, patch: any) => {
    const clauses = cond.clauses.map((c: any, j: number) => j === i ? { ...c, ...patch } : c)
    set({ clauses })
  }
  const addClause = () => set({ clauses: [...cond.clauses, { field: 'age', op: 'GTE', value: 40 }] })
  const addNested = () => set({ clauses: [...cond.clauses, { logic: 'OR', negate: false, clauses: [] }] })
  const removeClause = (i: number) => set({ clauses: cond.clauses.filter((_: any, j: number) => j !== i) })

  return (
    <div style={{ border: '1px solid var(--alpha-12)', borderRadius: 8, padding: 10, background: 'var(--alpha-02)', marginBottom: 8 }}>
      <div style={{ display: 'flex', gap: 8, alignItems: 'center', marginBottom: 8 }}>
        <Select size="small" value={cond.logic} style={{ width: 80 }}
          onChange={(v) => set({ logic: v })}>
          <Option value="AND">AND</Option><Option value="OR">OR</Option>
        </Select>
        <Select size="small" value={cond.negate ? 'NOT' : 'NORM'} style={{ width: 70 }}
          onChange={(v) => set({ negate: v === 'NOT' })}>
          <Option value="NORM">normal</Option><Option value="NOT">NOT</Option>
        </Select>
        <span style={{ fontSize: 11, color: 'var(--slate-500)' }}>when <b>all</b> (or any, if OR) clauses hold</span>
      </div>
      {cond.clauses.map((cl: any, i: number) => (
        <div key={i} style={{ display: 'flex', gap: 6, alignItems: 'center', marginBottom: 6 }}>
          {cl.clauses ? (
            <>
              <div style={{ flex: 1 }}>
                <ConditionBuilder value={cl} depth={depth + 1}
                  onChange={(v: any) => updateClause(i, { ...v })} />
              </div>
            </>
          ) : (
            <>
              <Select size="small" value={cl.field} style={{ width: 150 }} onChange={(v) => updateClause(i, { field: v })}>
                {LOOKUP_FIELDS.map(k => <Option key={k} value={k}>{k}</Option>)}
              </Select>
              <Select size="small" value={cl.op} style={{ width: 130 }} onChange={(v) => updateClause(i, { op: v })}>
                {COMPARE_OPS.map(o => <Option key={o.value} value={o.value}>{o.label}</Option>)}
              </Select>
              {cl.op === 'BETWEEN' ? (
                <>
                  <InputNumber size="small" style={{ width: 90 }} value={cl.min} placeholder="min"
                    onChange={(v) => updateClause(i, { min: v })} />
                  <InputNumber size="small" style={{ width: 90 }} value={cl.max} placeholder="max"
                    onChange={(v) => updateClause(i, { max: v })} />
                </>
              ) : (['IN', 'NOT_IN', 'CONTAINS_ANY', 'NOT_CONTAINS_ANY'].includes(cl.op) ? (
                <Input size="small" style={{ width: 200 }} value={Array.isArray(cl.value) ? cl.value.join(', ') : (cl.value || '')}
                  placeholder="comma-separated values"
                  onChange={(e) => updateClause(i, { value: e.target.value.split(',').map(v => v.trim()).filter(v => v) })} />
              ) : (
                <Input size="small" style={{ width: 110 }} value={cl.value}
                  onChange={(e) => updateClause(i, { value: e.target.value })} />
              ))}
              <Button size="small" type="text" danger icon={<DeleteOutlined />} onClick={() => removeClause(i)} />
            </>
          )}
        </div>
      ))}
      {depth < 3 && (
        <div style={{ display: 'flex', gap: 8 }}>
          <Button size="small" icon={<PlusOutlined />} onClick={addClause}>Add condition</Button>
          <Button size="small" icon={<PlusOutlined />} onClick={addNested}>Add group (AND/OR)</Button>
        </div>
      )}
    </div>
  )
}

// ─────────────────────────── Step editor modal ─────────────────────
function FormulaModal({ formula, refTables, onClose, onSaved }: any) {
  const [steps, setSteps] = useState<any[]>(formula.steps || [])
  const [userLabels, setUserLabels] = useState<any[]>([])
  const [scales, setScales] = useState<any[]>([])
  const [cond, setCond] = useState<any>(null)
  const [expression, setExpression] = useState('')
  const [expressionScaleId, setExpressionScaleId] = useState<string | undefined>()
  const [expressionPreview, setExpressionPreview] = useState<any>(null)
  const [expressionLoading, setExpressionLoading] = useState(false)
  const [stepForm] = Form.useForm()
  const [editingHeader, setEditingHeader] = useState(false)
  const [headerData, setHeaderData] = useState({
    formula_name: '',
    description: '',
    is_active: true,
    effective_date: null as string | null,
    expiry_date: null as string | null,
  })
  // Local formula state for display mode (updated after save)
  const [formulaData, setFormulaData] = useState(formula)
  const structuralOp = Form.useWatch('operator', stepForm) || '+'

  // Initialize header data when formula changes or edit mode opens
  useEffect(() => {
    setHeaderData({
      formula_name: formulaData.formula_name || '',
      description: formulaData.description || '',
      is_active: formulaData.is_active ?? true,
      effective_date: formulaData.effective_date ? formulaData.effective_date.split('T')[0] : null,
      expiry_date: formulaData.expiry_date ? formulaData.expiry_date.split('T')[0] : null,
    })
  }, [formulaData, editingHeader])

  // Sync local formulaData when prop changes (e.g., parent passes new formula)
  useEffect(() => {
    setFormulaData(formula)
  }, [formula])

  // Load user labels for the USER_LABEL dropdown. For a product-scoped formula
  // prefer the labels its formulas already use, but fall back to the full list
  // so a fresh formula can still reference a brand-new label.
  useEffect(() => {
    formulaAPI.listUserLabels(formula.product_code || undefined).then(({ data }: any) => {
      const all = data || []
      if (formula.product_code) {
        const used = all.filter((l: any) => l.used_by_product)
        setUserLabels(used.length ? used : all)
      } else {
        setUserLabels(all)
      }
    }).catch(() => {})

    // Determine scale type based on formula type
    const premiumFormulaTypes = ['PREMIUM', 'BASE_PREMIUM', 'SUBSTANDARD_LOADING', 'FLAT_EXTRA', 'GST', 'FCL']
    const scaleType = premiumFormulaTypes.includes(formula.formula_type) ? 'PREMIUM' : 'UW'

    // Load appropriate scales for RATE_SCALE dropdown. Reload on each formula change
    // to ensure fresh data and handle cases where scales were added after modal opened.
    formulaAPI.listScales({ scale_type: scaleType })
      .then(({ data }: any) => setScales(data || []))
      .catch((e: any) => {
        const status = e?.response?.status
        if (status === 401 || status === 403) {
          // Auth error - interceptor will redirect to login, but show message first
          message.error('Session expired. Please log in again.')
        } else if (status === 404) {
          message.info('No scales found')
        } else {
          message.error(e?.response?.data?.detail || 'Failed to load scales')
        }
      })
  }, [formula.id, formula.formula_type])

  const nextSeq = (rows: any[]) =>
    Math.max(0, ...rows.map(row => Number(row.seq_no) || 0)) + 10
  const expressionUsesRateScale = /rate[\s_-]+scale/i.test(expression)

  const addStep = async () => {
    const v = await stepForm.validateFields()
    if (v.operator === 'IF') {
      // A condition tree is required on IF steps (else the branch never runs).
      if (!cond || !Array.isArray(cond.clauses) || cond.clauses.length === 0) {
        message.warning('Add at least one condition to the IF step')
        return
      }
      v.condition = cond
    }
    try {
      await formulaAPI.addStep(formula.id, v)
      message.success('Step added')
      const { data } = await formulaAPI.get(formula.id)
      const latestSteps = data.steps || []
      setSteps(latestSteps)
      stepForm.resetFields()
      stepForm.setFieldsValue({ seq_no: nextSeq(latestSteps) })
      setCond(null)
    } catch (e: any) { message.error(e.message) }
  }
  const removeStep = async (stepId: string) => {
    try {
      await formulaAPI.removeStep(formula.id, stepId)
      const { data } = await formulaAPI.get(formula.id)
      const latestSteps = data.steps || []
      setSteps(latestSteps)
      stepForm.setFieldsValue({ seq_no: nextSeq(latestSteps) })
    } catch (e: any) { message.error(e.message) }
  }

  const previewExpression = async () => {
    if (!expression.trim()) {
      message.warning('Enter a formula first')
      return
    }
    // Validate: if expression uses rate scale, a scale must be selected
    if (expressionUsesRateScale && !expressionScaleId) {
      message.error('Select a rate scale before converting a formula that uses RATE_SCALE')
      return
    }
    setExpressionLoading(true)
    setExpressionPreview(null)
    try {
      const { data } = await formulaAPI.parseExpression({
        expression,
        formula_type: formula.formula_type,
        scale_id: expressionScaleId,
      })
      setExpressionPreview(data)
    } catch (e: any) {
      // Backend returns structured error: { error_code, message, ... }
      const msg = e.response?.data?.message || e.response?.data?.detail || e.message || 'Formula could not be converted'
      message.error(msg)
    } finally { setExpressionLoading(false) }
  }

  const applyExpression = async () => {
    if (!expression.trim()) {
      message.warning('Enter a formula first')
      return
    }
    // Validate: if expression uses rate scale, a scale must be selected
    if (expressionUsesRateScale && !expressionScaleId) {
      message.error('Select a rate scale before applying a formula that uses RATE_SCALE')
      return
    }
    setExpressionLoading(true)
    try {
      const { data } = await formulaAPI.applyExpression(formula.id, {
        expression,
        scale_id: expressionScaleId,
      })
      const generatedSteps = data.steps || []
      setSteps(generatedSteps)
      stepForm.setFieldsValue({ seq_no: nextSeq(generatedSteps) })
      setExpressionPreview(data)
      message.success('Formula converted to sentences and saved')
    } catch (e: any) {
      // Backend returns structured error: { error_code, message, ... }
      const msg = e.response?.data?.message || e.response?.data?.detail || e.message || 'Formula could not be saved'
      message.error(msg)
    } finally { setExpressionLoading(false) }
  }

  const structural = (r: any) => STRUCTURAL_OPS.has(r.operator)
  const stepCols = [
    { title: Titled('Seq', 'seq_no'), dataIndex: 'seq_no', width: 60, render: (v: number) => <span style={mono}>{v}</span> },
    { title: Titled('Op', 'operator'), dataIndex: 'operator', width: 90, render: (v: string) =>
      <Tag color={OP_META[v]?.color}>{OP_META[v]?.label || v}</Tag> },
    { title: Titled('Factor', 'factor'), dataIndex: 'factor', width: 70, render: (v: number, r: any) =>
      structural(r) ? <span style={{ color: 'var(--slate-500)' }}>—</span> : <span style={mono}>{v}</span> },
    { title: Titled('Parameter', 'parameter_type'), dataIndex: 'parameter_type', render: (v: string, r: any) =>
      structural(r) ? <span style={{ color: 'var(--slate-500)', fontSize: 11 }}>—</span> :
      <span style={{ fontSize: 11 }}>
        <Tag color="blue">{v}</Tag>
        {v === 'REFERENCE_TABLE' && r.reference_table_id
          ? <span style={mono}>→ {refTables.find((t: any) => t.id === r.reference_table_id)?.table_code || r.reference_table_id.slice(0, 8)}</span>
          : v === 'USER_VALUE' ? <span style={mono}>= {r.user_value}</span>
             : r.user_label ? <span style={mono}>· {r.user_label}</span>
               : r.context_key ? <span style={mono}>· {r.context_key}</span> : null}
      </span> },
    { title: Titled('Condition', 'condition'), dataIndex: 'condition', render: (c: any, r: any) =>
      r.operator === 'IF' ? <span style={{ fontSize: 11, color: 'var(--teal-300)', fontFamily: 'var(--font-mono)' }}>{conditionText(c)}</span>
        : <span style={{ color: 'var(--slate-500)' }}>—</span> },
    { title: '', width: 60, render: (_: any, r: any) => (
      <Popconfirm title="Delete step?" onConfirm={() => removeStep(r.id)}>
        <Button size="small" type="text" danger icon={<DeleteOutlined />} />
      </Popconfirm>
    ) },
  ]

  const saveHeader = async () => {
    // Validate required fields
    if (!headerData.formula_name.trim()) {
      message.error('Formula name is required')
      return
    }
    // effective_date cannot be null (NOT NULL constraint in DB) - default to today if cleared
    // expiry_date can be null (nullable in DB)
    const payload = {
      ...headerData,
      effective_date: headerData.effective_date || new Date().toISOString().split('T')[0],
      expiry_date: headerData.expiry_date || null,
    }
    try {
      await formulaAPI.update(formulaData.id, payload)
      message.success('Formula header updated')
      setEditingHeader(false)
      const { data } = await formulaAPI.get(formulaData.id)
      setFormulaData(data)  // Update local state for display mode
      onSaved?.()
      setSteps(data.steps || [])
    } catch (e: any) { message.error(e.message) }
  }

  return (
    <Modal open onCancel={onClose} width={720} title={`Formula · ${formula.formula_name}`}
      footer={[<Button key="done" type="primary" onClick={onClose}>Done</Button>]}>
      <div style={{ marginBottom: 12 }}>
        <Space wrap>
          <Tag color={TYPE_COLOR[formula.formula_type] || 'default'}>{formula.formula_type}</Tag>
          {formula.product_code ? <Tag>Product: {formula.product_code}</Tag> : <Tag color="green">System-wide</Tag>}
          <span style={mono}>{steps.length} steps</span>
        </Space>
      </div>

      {/* Formula Header Editor */}
      <Card size="small" title={editingHeader ? 'Edit Formula Header' : 'Formula Details'} style={{ marginBottom: 14 }}>
        {!editingHeader ? (
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: 24, fontSize: 13 }}>
            <div><strong>Name:</strong> {formulaData.formula_name}</div>
            <div><strong>Type:</strong> {formulaData.formula_type}</div>
            <div><strong>Product:</strong> {formulaData.product_code || 'System-wide'}</div>
            <div><strong>Active:</strong> {formulaData.is_active ? '✓ Yes' : '✗ No'}</div>
            <div><strong>Effective:</strong> {formulaData.effective_date ? formulaData.effective_date.split('T')[0] : 'Immediate'}</div>
            <div><strong>Expiry:</strong> {formulaData.expiry_date ? formulaData.expiry_date.split('T')[0] : 'Never'}</div>
            {formulaData.description && <div style={{ width: '100%' }}><strong>Description:</strong> {formulaData.description}</div>}
          </div>
        ) : (
          <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
            <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
              <label style={{ fontSize: 13, fontWeight: 500, color: 'var(--text-secondary)' }}>Formula Name <span style={{ color: 'red' }}>*</span></label>
              <Input
                value={headerData.formula_name}
                onChange={e => setHeaderData(prev => ({ ...prev, formula_name: e.target.value }))}
                placeholder="Enter formula name"
                style={{ width: '100%' }}
              />
            </div>
            <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
              <label style={{ fontSize: 13, fontWeight: 500, color: 'var(--text-secondary)' }}>Description</label>
              <Input
                value={headerData.description}
                onChange={e => setHeaderData(prev => ({ ...prev, description: e.target.value }))}
                placeholder="Optional description"
                style={{ width: '100%' }}
              />
            </div>
            <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
              <label style={{ fontSize: 13, fontWeight: 500, color: 'var(--text-secondary)' }}>Active</label>
              <Switch
                checked={headerData.is_active}
                onChange={checked => setHeaderData(prev => ({ ...prev, is_active: checked }))}
                checkedChildren="Yes"
                unCheckedChildren="No"
              />
            </div>
            <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
              <label style={{ fontSize: 13, fontWeight: 500, color: 'var(--text-secondary)' }}>Effective Date</label>
              <DatePicker
                format="YYYY-MM-DD"
                placeholder="Optional: future activation"
                allowClear
                value={headerData.effective_date ? dayjs(headerData.effective_date) : null}
                onChange={(date) => setHeaderData(prev => ({ ...prev, effective_date: date ? date.format('YYYY-MM-DD') : null }))}
                style={{ width: '100%' }}
              />
            </div>
            <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
              <label style={{ fontSize: 13, fontWeight: 500, color: 'var(--text-secondary)' }}>Expiry Date</label>
              <DatePicker
                format="YYYY-MM-DD"
                placeholder="Optional: auto-expire"
                allowClear
                value={headerData.expiry_date ? dayjs(headerData.expiry_date) : null}
                onChange={(date) => setHeaderData(prev => ({ ...prev, expiry_date: date ? date.format('YYYY-MM-DD') : null }))}
                style={{ width: '100%' }}
              />
            </div>
            <Space>
              <Button type="primary" onClick={saveHeader}>Save</Button>
              <Button onClick={() => setEditingHeader(false)}>Cancel</Button>
            </Space>
          </div>
        )}
        <div style={{ marginTop: 8 }}>
          {editingHeader ? null : (
            <Button type="text" icon={<EditOutlined />} onClick={() => setEditingHeader(true)}>Edit Header</Button>
          )}
        </div>
      </Card>

      <Card size="small" title="Optional: enter formula directly" style={{ marginBottom: 14 }}>
        <Typography.Text type="secondary" style={{ display: 'block', fontSize: 11, marginBottom: 8 }}>
          Use numbers, supported basis names, +, −, ×/x, ÷ and parentheses.
          Example: <span style={mono}>.01 x sum assured</span>. The expression is
          converted into the same typed sentences used by the formula engine.
          Sequential products such as <span style={mono}>sum assured x rate scale - 5000</span>
          are expanded into multiple steps; select the rate scale when prompted.
          Numeric user labels can be entered by key, for example <span style={mono}>rider_sa x .01</span>.
          Reference tables, employer-code lookups, and conditions remain in the manual builder.
          The manual sentence builder below remains available; existing steps
          change only when you explicitly apply this formula.
        </Typography.Text>
        <Input.TextArea value={expression} onChange={e => setExpression(e.target.value)}
          rows={2} placeholder="e.g. .01 x sum assured + annual salary x .02" />
        {userLabels.length > 0 && (
          <Typography.Text type="secondary" style={{ display: 'block', fontSize: 11, marginTop: 6 }}>
            Numeric user labels: {userLabels.map((label: any) => label.label_key).join(', ')}
          </Typography.Text>
        )}
        {expressionUsesRateScale && (
          <Select showSearch optionFilterProp="label" allowClear
            value={expressionScaleId} onChange={setExpressionScaleId}
            placeholder="Select the rate scale used by this formula"
            style={{ width: '100%', marginTop: 8 }}>
            {scales.map((scale: any) => (
              <Option key={scale.id} value={scale.id} label={scale.name}>
                {scale.name} <span style={{ color: 'var(--slate-400)', fontSize: 11 }}>· {scale.scale_type}</span>
              </Option>
            ))}
          </Select>
        )}
        <Space style={{ marginTop: 8 }}>
          <Button onClick={previewExpression} loading={expressionLoading}>Convert to sentences</Button>
          <Button type="primary" onClick={applyExpression} loading={expressionLoading}
            disabled={!expression.trim()}>Apply converted steps</Button>
        </Space>
        {expressionPreview && (
          <div style={{ marginTop: 12 }}>
            <Typography.Text code style={{ display: 'block', marginBottom: 8 }}>
              {expressionPreview.sentence}
            </Typography.Text>
            <Table size="small" rowKey="seq_no" pagination={false}
              dataSource={expressionPreview.steps || []}
              columns={[
                { title: 'Seq', dataIndex: 'seq_no', width: 55, render: (v: number) => <span style={mono}>{v}</span> },
                { title: 'Generated sentence', dataIndex: 'description' },
                { title: 'Parameter', dataIndex: 'parameter_type', width: 150, render: (v: string) => <Tag color="blue">{v}</Tag> },
              ]} />
          </div>
        )}
      </Card>

      <Table size="small" rowKey="id" dataSource={steps} columns={stepCols} pagination={false} style={{ marginBottom: 14 }} />

      {steps.length === 0 && (
        <div style={{ ...card, padding: '8px 12px', marginBottom: 12 }}>
          <span style={{ fontSize: 12, color: 'var(--slate-500)' }}>
            No steps yet — add your first step below. Steps run in <b>Seq</b> order on the running total:
            <span style={mono}> result = result op (factor × value)</span>
          </span>
        </div>
      )}

      <Form form={stepForm} layout="inline" initialValues={{ operator: '+', factor: 1, seq_no: (steps.length + 1) * 10, parameter_type: 'USER_VALUE' }}
        style={{ rowGap: 8, flexWrap: 'wrap' }}>
        <Form.Item name="seq_no" label="Seq"><InputNumber style={{ width: 70 }} /></Form.Item>
        <Form.Item name="operator" label="Op" rules={[{ required: true, message: 'Required' }]}>
          <Select style={{ width: 130 }} onChange={() => setCond(null)}>{OPERATORS.map(o => <Option key={o.value} value={o.value}>{o.label}</Option>)}</Select>
        </Form.Item>
        {structuralOp === 'IF' && (
          <div style={{ width: '100%' }}>
            <div style={{ fontSize: 11, color: 'var(--slate-500)', marginBottom: 6 }}>
              <b>IF</b> the condition below holds, the following steps run — otherwise the <b>ELSE</b> branch (or <b>ENDIF</b>) runs:
            </div>
            <ConditionBuilder value={cond} onChange={setCond} />
          </div>
        )}
        {structuralOp === 'ELSE' && (
          <div style={{ fontSize: 11, color: 'var(--slate-500)', alignSelf: 'center' }}>
            Marks the <b>false branch</b> of the nearest IF. No operand needed.
          </div>
        )}
        {structuralOp === 'ENDIF' && (
          <div style={{ fontSize: 11, color: 'var(--slate-500)', alignSelf: 'center' }}>
            Ends the nearest IF block. The running total continues from here. No operand needed.
          </div>
        )}
        {!STRUCTURAL_OPS.has(structuralOp) && (
          <>
        <Form.Item name="factor" label="Factor"><InputNumber style={{ width: 90 }} /></Form.Item>
        <Form.Item name="parameter_type" label="Parameter" rules={[{ required: true, message: 'Select a parameter' }]}>
          <Select style={{ width: 230 }} showSearch optionFilterProp="label">
            {FORMULA_PARAMETERS.map(parameter => <Option key={parameter.value} value={parameter.value} label={`${parameter.label} ${parameter.value}`}>
              {parameter.label} <span style={{ color: 'var(--slate-400)', fontSize: 11 }}>· {parameter.value}</span>
            </Option>)}
          </Select>
        </Form.Item>
        <Form.Item noStyle shouldUpdate={(p, n) => p.parameter_type !== n.parameter_type}>
          {({ getFieldValue }) => {
            const pt = getFieldValue('parameter_type')
            if (pt === 'USER_VALUE') return (
              <Form.Item name="user_value" label="Value" rules={[{ required: true, message: 'Value required' }]}>
                <InputNumber />
              </Form.Item>
            )
            if (pt === 'REFERENCE_TABLE') return (
              <>
                <Form.Item name="reference_table_id" label="Ref Table">
                  {refTables.length ? (
                    <Select showSearch style={{ width: 230 }} allowClear placeholder="Select a table" optionFilterProp="label"
                      onChange={(v) => {
                        const t = refTables.find((x: any) => x.id === v)
                        if (t?.key_field) stepForm.setFieldsValue({ user_label: t.key_field })
                      }}>
                      {refTables.map((t: any) => (
                        <Option key={t.id} value={t.id} label={`${t.table_code} · ${t.table_name}`}>
                          <span>{t.table_code}</span> <span style={{ color: 'var(--slate-400)', fontSize: 11 }}>· {t.table_name}</span>
                        </Option>
                      ))}
                    </Select>
                  ) : (
                    <span style={{ fontSize: 11, color: 'var(--slate-500)', lineHeight: 2 }}>
                      No reference tables yet — create one in the <b>Reference Tables</b> tab first.
                    </span>
                  )}
                </Form.Item>
                <Form.Item name="user_label" label="Lookup key">
                  <Select showSearch style={{ width: 190 }} allowClear placeholder="Keyed on…" optionFilterProp="label">
                    {LOOKUP_FIELDS.map(k => <Option key={k} value={k} label={k}>{k}</Option>)}
                  </Select>
                </Form.Item>
              </>
            )
            if (pt === 'USER_LABEL') return (
              <Form.Item name="user_label" label="User label">
                {userLabels.length
                  ? <Select showSearch style={{ width: 220 }} placeholder="Select a label" optionFilterProp="label">
                      {userLabels.map(l => (
                        <Option key={l.label_key} value={l.label_key} label={`${l.label_name} (${l.label_key})`}>
                          <span>{l.label_name}</span> <span style={{ color: 'var(--slate-400)', fontSize: 11 }}>· {l.label_key}</span>
                        </Option>
                      ))}
                    </Select>
                  : <Input style={{ width: 160 }} placeholder="label_key" />}
              </Form.Item>
            )
            if (pt === 'RATE_SCALE') return (
              <Form.Item name="scale_id" label="Scale" rules={[{ required: true, message: 'Select a scale' }]}>
                <Select showSearch style={{ width: 240 }} placeholder="Select a rate scale" optionFilterProp="label">
                  {scales.map((s: any) => (
                    <Option key={s.id} value={s.id} label={s.name}>
                      {s.name} <span style={{ color: 'var(--slate-400)', fontSize: 11 }}>· {s.scale_type}</span>
                    </Option>
                  ))}
                </Select>
              </Form.Item>
            )
            if (pt === 'CONTEXT_FIELD') return (
              <Form.Item name="context_key" label="Context field" rules={[{ required: true, message: 'Select a context field' }]}>
                <Select showSearch style={{ width: 260 }} placeholder="Select a typed field" optionFilterProp="label">
                  {CONTEXT_FIELDS.map(field => (
                    <Option key={field.key} value={field.key} label={`${field.label} ${field.key}`}>
                      {field.label} <span style={{ color: 'var(--slate-400)', fontSize: 11 }}>· {field.unit}</span>
                    </Option>
                  ))}
                </Select>
              </Form.Item>
            )
            if (pt === 'EMPLOYER_CODE') return (
              <div style={{ fontSize: 11, color: 'var(--slate-500)', alignSelf: 'center', maxWidth: 230 }}>
                ⚠ Employer code isn't a numeric operand — reference it via a <b>REFERENCE_TABLE</b> step (EXACT match) instead.
              </div>
            )
            if (AUTO_PARAMS.has(pt)) return (
              <div style={{ fontSize: 11, color: 'var(--slate-500)', alignSelf: 'center' }}>
                ✓ auto — resolved from the applicant/benefit, no value needed
              </div>
            )
            return <Form.Item name="user_label" label="Label / key"><Input style={{ width: 160 }} /></Form.Item>
          }}
        </Form.Item>
          </>
        )}
        <Form.Item><Button type="primary" icon={<PlusOutlined />} onClick={addStep}>Add Step</Button></Form.Item>
      </Form>
    </Modal>
  )
}

// ─────────────────────────── Formulas tab ──────────────────────────
function FormulasTab({ tick }: { tick: number }) {
  const [rows, setRows] = useState<any[]>([])
  const [loading, setLoading] = useState(true)
  const [typeFilter, setTypeFilter] = useState<string | undefined>()
  const [open, setOpen] = useState(false)
  const [viewing, setViewing] = useState<any>(null)
  const [refTables, setRefTables] = useState<any[]>([])
  const [form] = Form.useForm()

  const load = async () => {
    setLoading(true)
    try {
      const { data } = await formulaAPI.list(typeFilter ? { formula_type: typeFilter } : {})
      setRows(data || [])
      const rt = await formulaAPI.listRefTables()
      setRefTables(rt.data || [])
    } catch (e: any) { message.error(e.message) }
    finally { setLoading(false) }
  }
  useEffect(() => { load() }, [tick, typeFilter])

  const create = async () => {
    const v = await form.validateFields()
    // effective_date cannot be null (NOT NULL constraint in DB) - default to today if not provided
    // expiry_date can be null (nullable in DB)
    const payload = {
      ...v,
      effective_date: v.effective_date || new Date().toISOString().split('T')[0],
      expiry_date: v.expiry_date || null,
    }
    try {
      const { data } = await formulaAPI.create(payload)
      message.success('Formula created — now add steps')
      setOpen(false); form.resetFields()
      const full = await formulaAPI.get(data.id)   // open step editor immediately
      setViewing(full.data)
    } catch (e: any) { message.error(e.message) }
  }

  const openFormula = async (r: any) => {
    try {
      const { data } = await formulaAPI.get(r.id)
      setViewing(data) // full header + steps
    } catch (e: any) { message.error(e.message) }
  }

  const cols = [
    { title: Titled('Name', 'formula_name'), dataIndex: 'formula_name', render: (v: string, r: any) =>
      <a onClick={() => openFormula(r)} style={{ color: 'var(--teal-300)' }}>{v}</a> },
    { title: Titled('Type', 'formula_type'), dataIndex: 'formula_type', width: 170, render: (v: string) => <Tag color={TYPE_COLOR[v] || 'default'}>{v}</Tag> },
    { title: Titled('Scope', 'product_code'), dataIndex: 'product_code', width: 120, render: (v?: string) => v ? <Tag>{v}</Tag> : <Tag color="green">System</Tag> },
    { title: Titled('Steps', 'step_count'), dataIndex: 'step_count', width: 70, render: (v: number) => <span style={mono}>{v ?? 0}</span> },
    { title: Titled('Active', 'is_active'), dataIndex: 'is_active', width: 80, render: (v: boolean) => (v ? <Tag color="green">✓</Tag> : <Tag color="red">✗</Tag>) },
    { title: '', width: 60, render: (_: any, r: any) => (
      <Popconfirm title="Delete formula?" onConfirm={() => {
        formulaAPI.remove(r.id).then(() => { message.success('Deleted'); load(); }).catch((e: any) => message.error(e.message));
      }}>
        <Button size="small" type="text" danger icon={<DeleteOutlined />} />
      </Popconfirm>
    ) },
  ]

  return (
    <div className="risk-card" style={card}>
      <Space style={{ marginBottom: 12 }} wrap>
        <Select value={typeFilter} placeholder="Filter by formula type" allowClear style={{ width: 220 }}
          onChange={setTypeFilter}>
          {FORMULA_TYPES.map(t => <Option key={t} value={t}>{t}</Option>)}
        </Select>
        <Button type="primary" icon={<PlusOutlined />} onClick={() => setOpen(true)}>New Formula</Button>
      </Space>
      <Table size="small" rowKey="id" dataSource={rows} columns={cols} loading={loading} pagination={{ pageSize: 12 }} />

      <Modal title="New Formula" open={open} onOk={create} onCancel={() => setOpen(false)} destroyOnClose>
        <Form form={form} layout="vertical" initialValues={{ formula_type: 'FCL', is_active: true }}>
          <Form.Item name="formula_name" label="Formula Name" rules={[{ required: true }]}><Input /></Form.Item>
          <Form.Item name="formula_type" label="Formula Type" rules={[{ required: true }]}>
            <Select>{FORMULA_TYPES.map(t => <Option key={t} value={t}>{t}</Option>)}</Select>
          </Form.Item>
          <Form.Item name="product_code" label="Product Code (blank = system-wide)">
            <Input placeholder="Leave blank for a shared system formula" />
          </Form.Item>
          <Form.Item name="description" label="Description"><Input /></Form.Item>
          <Form.Item name="is_active" label="Active" valuePropName="checked">
            <Switch checkedChildren="Yes" unCheckedChildren="No" />
          </Form.Item>
          <Form.Item name="effective_date" label="Effective Date">
            <DatePicker format="YYYY-MM-DD" placeholder="Optional: future activation" />
          </Form.Item>
          <Form.Item name="expiry_date" label="Expiry Date">
            <DatePicker format="YYYY-MM-DD" placeholder="Optional: auto-expire" />
          </Form.Item>
        </Form>
      </Modal>

      {viewing && (
        <FormulaModal key={viewing.id} formula={viewing} refTables={refTables}
          onClose={() => { setViewing(null); load() }}
          onSaved={() => load()} />
      )}
    </div>
  )
}

// ─────────────────────────── Reference tables tab ──────────────────
function RefTablesTab({ tick }: { tick: number }) {
  const [rows, setRows] = useState<any[]>([])
  const [loading, setLoading] = useState(true)
  const [open, setOpen] = useState(false)
  const [viewing, setViewing] = useState<any>(null)
  const [form] = Form.useForm()
  const [rowForm] = Form.useForm()

  const load = async () => {
    setLoading(true)
    try { const { data } = await formulaAPI.listRefTables(); setRows(data || []) }
    catch (e: any) { message.error(e.message) } finally { setLoading(false) }
  }
  useEffect(() => { load() }, [tick])

  const create = async () => {
    try {
      await formulaAPI.createRefTable(await form.validateFields())
      message.success('Reference table created'); setOpen(false); form.resetFields(); load()
    } catch (e: any) { message.error(e.message) }
  }
  const openViewer = async (id: string) => {
    try { const { data } = await formulaAPI.getRefTable(id); setViewing(data) }
    catch (e: any) { message.error(e.message) }
  }
  const addRow = async () => {
    const v = await rowForm.validateFields()
    try {
      await formulaAPI.addRefRow(viewing.id, v)
      message.success('Row added')
      const { data } = await formulaAPI.getRefTable(viewing.id); setViewing(data)
      rowForm.resetFields()
    } catch (e: any) { message.error(e.message) }
  }
  const removeRow = async (rowId: string) => {
    try {
      await formulaAPI.removeRefRow(viewing.id, rowId)
      const { data } = await formulaAPI.getRefTable(viewing.id); setViewing(data)
    } catch (e: any) { message.error(e.message) }
  }

  const cols = [
    { title: Titled('Code', 'table_code'), dataIndex: 'table_code', render: (v: string) => <span style={mono}>{v}</span> },
    { title: Titled('Name', 'table_name'), dataIndex: 'table_name', render: (v: string, r: any) =>
      <a onClick={() => openViewer(r.id)} style={{ color: 'var(--teal-300)' }}>{v}</a> },
    { title: Titled('Key', 'key_field'), dataIndex: 'key_field', width: 130, render: (v?: string) =>
      v ? <Tag color="purple" style={{ fontFamily: 'var(--font-mono)', fontSize: 11 }}>{v}</Tag> : <span style={{ color: 'var(--slate-400)' }}>—</span> },
    { title: Titled('Rows', 'row_count'), dataIndex: 'row_count', width: 70, render: (v: number) => <span style={mono}>{v ?? 0}</span> },
  ]

  return (
    <div className="risk-card" style={card}>
      <Button type="primary" icon={<PlusOutlined />} style={{ marginBottom: 12 }} onClick={() => setOpen(true)}>New Reference Table</Button>
      <Table size="small" rowKey="id" dataSource={rows} columns={cols} loading={loading} pagination={false} />

      <Modal title="New Reference Table" open={open} onOk={create} onCancel={() => setOpen(false)} destroyOnClose>
        <Form form={form} layout="vertical" initialValues={{ is_active: true }}>
          <Form.Item name="table_code" label="Table Code (e.g. FCL_MEMBER_COUNT_SCALE)" rules={[{ required: true }]}><Input /></Form.Item>
          <Form.Item name="table_name" label="Table Name" rules={[{ required: true }]}><Input /></Form.Item>
          <Form.Item name="key_field" label="Key field — applicant input this table is looked up by">
            <Select showSearch allowClear placeholder="e.g. age, annual_salary, employer_code" optionFilterProp="label">
              {LOOKUP_FIELDS.map(k => <Option key={k} value={k} label={k}>{k}</Option>)}
            </Select>
          </Form.Item>
          <Form.Item name="description" label="Description"><Input /></Form.Item>
        </Form>
      </Modal>

      {viewing && (
        <Modal open onCancel={() => setViewing(null)} footer={null} width={700}
          title={`Reference Table · ${viewing.table_code}`} destroyOnClose>
          <Table size="small" rowKey="id" dataSource={viewing.rows || []} pagination={{ pageSize: 8 }}
            columns={[
              { title: Titled('Match', 'match_type'), dataIndex: 'match_type', width: 80, render: (v: string) => <Tag color={v === 'BAND' ? 'blue' : 'purple'}>{v}</Tag> },
              { title: Titled('From', 'band_min'), dataIndex: 'band_min', width: 90, render: (v?: number) => v ?? '—' },
              { title: Titled('To', 'band_max'), dataIndex: 'band_max', width: 90, render: (v?: number) => v ?? '∞' },
              { title: Titled('Match Value', 'match_value'), dataIndex: 'match_value', width: 120, render: (v?: string) => v || '—' },
              { title: Titled('Output', 'output_value'), dataIndex: 'output_value', render: (v: number) => <span style={mono}>{v.toLocaleString('en-IN')}</span> },
              { title: '', width: 50, render: (_: any, r: any) => (
                <Popconfirm title="Delete row?" onConfirm={() => removeRow(r.id)}>
                  <Button size="small" type="text" danger icon={<DeleteOutlined />} />
                </Popconfirm>
              ) },
            ]} />
          <Form form={rowForm} layout="inline" initialValues={{ match_type: 'BAND', output_value: 0 }}
            style={{ marginTop: 14, rowGap: 8, flexWrap: 'wrap' }}>
            <Form.Item name="match_type" label="Match"><Select style={{ width: 110 }}>
              <Option value="BAND">BAND</Option><Option value="EXACT">EXACT</Option>
            </Select></Form.Item>
            <Form.Item noStyle shouldUpdate={(p, n) => p.match_type !== n.match_type}>
              {({ getFieldValue }) => getFieldValue('match_type') === 'BAND' ? (
                <>
                  <Form.Item name="band_min" label="From"><InputNumber /></Form.Item>
                  <Form.Item name="band_max" label="To"><InputNumber placeholder="∞" /></Form.Item>
                </>
              ) : (
                <Form.Item name="match_value" label="Exact value"><Input style={{ width: 150 }} /></Form.Item>
              )}
            </Form.Item>
            <Form.Item name="output_value" label="Output"><InputNumber /></Form.Item>
            <Form.Item name="sort_order" label="Order" initialValue={0}><InputNumber /></Form.Item>
            <Form.Item><Button type="primary" icon={<PlusOutlined />} onClick={addRow}>Add Row</Button></Form.Item>
          </Form>
        </Modal>
      )}
    </div>
  )
}

// ─────────────────────────── Page ──────────────────────────────────
export default function FormulaEnginePage() {
  const [tick, setTick] = useState(0)
  const items = [
    { key: 'formulas', label: 'Formulas', children: <FormulasTab tick={tick} /> },
    { key: 'ref-tables', label: 'Reference Tables', children: <RefTablesTab tick={tick} /> },
  ]
  return (
    <div style={{ padding: 20 }}>
      <Card bordered={false} style={{ background: 'transparent', marginBottom: 14, padding: '0 4px' }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
          <div>
            <Typography.Title level={4} style={{ margin: 0, color: 'var(--teal-300)' }}>Formula Engine</Typography.Title>
            <Typography.Text type="secondary" style={{ fontSize: 12 }}>
              System-level Business Formula Engine · premium / benefit / FCL / SAR · reference tables
            </Typography.Text>
          </div>
          <Button icon={<ReloadOutlined />} onClick={() => setTick(t => t + 1)}>Refresh</Button>
        </div>
      </Card>
      <Tabs items={items} />
    </div>
  )
}
