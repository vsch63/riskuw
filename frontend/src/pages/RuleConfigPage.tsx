import { useEffect, useState, useMemo } from 'react'
import {
  Table, Tag, Button, Select, Spin, Switch, InputNumber,
  message, Form, Input, Tabs, Popconfirm, Modal, Checkbox,
  Space, Divider,
} from 'antd'
import {
  ReloadOutlined, PlusOutlined, DeleteOutlined, SearchOutlined,
  LinkOutlined, SettingOutlined, BookOutlined, ThunderboltOutlined,
} from '@ant-design/icons'
import { api, bundlesAPI } from '../api/client'
import { Titled } from '../components/ColHint'

const { Option } = Select
const { TextArea } = Input

// ── Constants ──────────────────────────────────────────────────────────────────
const DEFAULT_FIELDS = [
  'age','bmi','gender','state','face_amount','occupation_class',
  'tobacco_status','dui_count','major_violation_count','systolic_bp',
  'diastolic_bp','diabetes_type','heart_condition','cancer_status',
  'hiv_positive','alcohol_use','hazardous_activity','cholesterol',
  'hdl','ldl','egfr','a1c','family_hx_cvd','family_hx_stroke',
  'annual_income','existing_coverage',
]
const OPERATORS  = ['>','<','>=','<=','==','!=','in','not_in']
const CATEGORIES = ['CUSTOM','BUILD','MEDICAL','FINANCIAL','LIFESTYLE','OCCUPATION','DRIVING','PRODUCT','STATE']
const OUTCOMES   = ['REFER','DECLINE','APPROVE','FLAT_EXTRA','TABLE_RATING','DEBIT_ONLY']
const STATUSES   = ['DRAFT','IN_REVIEW','APPROVED','DEPLOYED','ARCHIVED']
const TABLE_RATINGS = [0,2,4,6,8,10,12,14,16]

const WORKFLOW: Record<string, string[]> = {
  DRAFT:     ['IN_REVIEW'],
  IN_REVIEW: ['APPROVED','DRAFT'],
  APPROVED:  ['DEPLOYED','IN_REVIEW'],
  DEPLOYED:  ['ARCHIVED'],
  ARCHIVED:  [],
}
const STATUS_COLOR: Record<string, string> = {
  DRAFT:'var(--slate-500)', IN_REVIEW:'#f59e0b', APPROVED:'#3b82f6', DEPLOYED:'#22c55e', ARCHIVED:'#ef4444',
}
const STATUS_EMOJI: Record<string, string> = {
  DRAFT:'📝', IN_REVIEW:'🔍', APPROVED:'✅', DEPLOYED:'🚀', ARCHIVED:'📦',
}

// ── Styles ─────────────────────────────────────────────────────────────────────
const card: React.CSSProperties = {
  background:'var(--alpha-02)', border:'1px solid var(--alpha-07)',
  borderRadius:10, padding:'20px 24px', marginBottom:16,
}
const secTitle: React.CSSProperties = {
  fontSize:11, fontWeight:600, color:'#6b7280',
  textTransform:'uppercase', letterSpacing:'0.08em', marginBottom:14,
}

// ── Types ──────────────────────────────────────────────────────────────────────
interface CustomRule {
  id?: string; rule_id?: string; rule_code?: string; rule_name?: string
  category?: string; status?: string; version?: string; priority?: number
  description?: string; product_code?: string; condition_logic?: string
  debit_points?: number; hard_stop?: boolean; requires_aps?: boolean
  effective_date?: string; expire_date?: string; created_at?: string
  conditions?: any; action?: any
}
interface CustomField {
  field_name: string; label?: string; data_type?: string; description?: string
}

// ══════════════════════════════════════════════════════════════════════════════
// TAB 1 — Rule Library (built-in)
// ══════════════════════════════════════════════════════════════════════════════
function RuleLibraryTab() {
  const [rules, setRules]       = useState<any[]>([])
  const [loading, setLoading]   = useState(true)
  const [search, setSearch]     = useState('')
  const [catFilter, setCat]     = useState('All')
  const [showFilter, setShow]   = useState('All')
  const [selectedRule, setSelectedRule] = useState<any|null>(null)
  const [detailOpen, setDetailOpen]     = useState(false)

  useEffect(() => {
    api.get('/rules/library').then(r => setRules(Array.isArray(r.data) ? r.data : []))
      .catch(() => setRules([]))
      .finally(() => setLoading(false))
  }, [])

  const cats = ['All', ...Array.from(new Set(rules.map(r => r.category || '—'))).sort()]

  const filtered = rules.filter(r => {
    const q   = search.toLowerCase()
    const mQ  = !q || (r.rule_id||'').toLowerCase().includes(q) || (r.rule_name||'').toLowerCase().includes(q) || (r.category||'').toLowerCase().includes(q)
    const mC  = catFilter === 'All' || r.category === catFilter
    const mS  = showFilter === 'All'
      || (showFilter === 'Hard stops'   && r.is_hard_stop)
      || (showFilter === 'Debits only'  && r.debits > 0 && !r.is_hard_stop)
      || (showFilter === 'Credits only' && r.credits > 0)
      || (showFilter === 'APS required' && r.aps_required)
    return mQ && mC && mS
  })

  const cols = [
    { title:Titled('Rule ID','rule_id'),   dataIndex:'rule_id',   width:100, render:(v:string) => <span style={{ fontFamily:'var(--font-mono,monospace)', color:'#00d4aa', fontWeight:600 }}>{v}</span> },
    { title:Titled('Rule Name','rule_name'), dataIndex:'rule_name'  },
    { title:Titled('Category','category'),  dataIndex:'category',  width:140 },
    { title:Titled('Debits','debit_points'),  dataIndex:'debits',  width:80  },
    { title:Titled('Credits','credit_points'), dataIndex:'credits', width:80  },
    { title:Titled('Flat Extra','flat_extra'), dataIndex:'flat_extra', width:100, render:(v:number) => v ? `$${v}/K` : '—' },
    { title:Titled('Hard Stop','hard_stop'), dataIndex:'is_hard_stop',  width:90,  render:(v:boolean) => v ? <Tag color="error">🔴</Tag> : '' },
    { title:Titled('APS','requires_aps'), dataIndex:'aps_required', width:70, render:(v:boolean) => v ? <Tag color="purple">📋</Tag> : '' },
  ]

  const handleRowClick = (record: any) => {
    setSelectedRule(record)
    setDetailOpen(true)
  }

  const detailStyle: React.CSSProperties = {
    background: 'var(--alpha-02)', border: '1px solid var(--alpha-07)',
    borderRadius: 10, padding: '20px 24px', marginTop: 16,
  }

  return (
    <div>
      <div style={{ fontSize:13, color:'#6b7280', marginBottom:16 }}>
        Core medical impairment rules — <strong style={{ color:'var(--slate-200)' }}>{rules.length} rules</strong> built into the engine. Read-only reference. Click a row to view details.
      </div>

      <div style={{ display:'grid', gridTemplateColumns:'repeat(3,1fr)', gap:12, marginBottom:20 }}>
        {[
          { label:'Total Rules',  value:rules.length,                           color:'#00d4aa' },
          { label:'Hard Stops',   value:rules.filter(r=>r.is_hard_stop).length,    color:'#ef4444' },
          { label:'APS Required', value:rules.filter(r=>r.aps_required).length, color:'#c084fc' },
        ].map(s => (
          <div key={s.label} style={{ background:'var(--alpha-025)', border:'1px solid var(--alpha-07)', borderRadius:10, padding:'12px 16px' }}>
            <div style={{ fontSize:20, fontWeight:700, color:s.color }}>{s.value}</div>
            <div style={{ fontSize:11, color:'#6b7280', marginTop:2 }}>{s.label}</div>
          </div>
        ))}
      </div>

      <div style={{ display:'flex', gap:10, marginBottom:16 }}>
        <Input prefix={<SearchOutlined style={{ color:'#6b7280' }}/>}
          placeholder="name, ID, category…" value={search}
          onChange={e => setSearch(e.target.value)} style={{ maxWidth:300 }} allowClear/>
        <Select value={catFilter} onChange={setCat} style={{ width:180 }}>
          {cats.map(c => <Option key={c} value={c}>{c}</Option>)}
        </Select>
        <Select value={showFilter} onChange={setShow} style={{ width:160 }}>
          {['All','Hard stops','Debits only','Credits only','APS required'].map(s => <Option key={s} value={s}>{s}</Option>)}
        </Select>
      </div>

      <div style={{ fontSize:12, color:'#6b7280', marginBottom:8 }}>Showing {filtered.length} of {rules.length} rules</div>

      {loading ? <Spin/> : (
        <Table
          dataSource={filtered}
          columns={cols}
          rowKey="rule_id"
          size="small"
          pagination={{ pageSize:20, showSizeChanger:false }}
          locale={{ emptyText: rules.length === 0 ? 'Rule library endpoint not available — rules are active in the engine.' : 'No rules match your filters' }}
          onRow={(record) => ({ style: { cursor: 'pointer' }, onClick: () => handleRowClick(record) })}
        />
      )}

      {/* Detail Modal */}
      {detailOpen && selectedRule && (
        <Modal
          title={`${selectedRule.rule_id} — ${selectedRule.rule_name}`}
          open={detailOpen}
          onOk={() => setDetailOpen(false)}
          onCancel={() => setDetailOpen(false)}
          width={720}
          footer={null}
        >
          <div style={detailStyle}>
            <div style={{ display:'grid', gridTemplateColumns:'repeat(2,1fr)', gap:16, marginBottom:16 }}>
              <div>
                <div style={{ fontSize:11, color:'#6b7280', textTransform:'uppercase', marginBottom:4 }}>Category</div>
                <div style={{ fontWeight:600 }}>{selectedRule.category}</div>
              </div>
              <div>
                <div style={{ fontSize:11, color:'#6b7280', textTransform:'uppercase', marginBottom:4 }}>Debit Points</div>
                <div style={{ fontWeight:600, color:'#ef4444' }}>{selectedRule.debits}</div>
              </div>
              <div>
                <div style={{ fontSize:11, color:'#6b7280', textTransform:'uppercase', marginBottom:4 }}>Credit Points</div>
                <div style={{ fontWeight:600, color:'#22c55e' }}>{selectedRule.credits}</div>
              </div>
              <div>
                <div style={{ fontSize:11, color:'#6b7280', textTransform:'uppercase', marginBottom:4 }}>Flat Extra</div>
                <div style={{ fontWeight:600 }}>{selectedRule.flat_extra ? `$${selectedRule.flat_extra}/K` : '—'}</div>
              </div>
              <div>
                <div style={{ fontSize:11, color:'#6b7280', textTransform:'uppercase', marginBottom:4 }}>Hard Stop</div>
                <div style={{ fontWeight:600 }}>{selectedRule.is_hard_stop ? <Tag color="error">🔴 Yes</Tag> : <Tag color="default">No</Tag>}</div>
              </div>
              <div>
                <div style={{ fontSize:11, color:'#6b7280', textTransform:'uppercase', marginBottom:4 }}>APS Required</div>
                <div style={{ fontWeight:600 }}>{selectedRule.aps_required ? <Tag color="purple">📋 Yes</Tag> : <Tag color="default">No</Tag>}</div>
              </div>
            </div>

            <Divider style={{ marginBottom:16 }} />

            <div style={{ marginBottom:16 }}>
              <div style={{ fontSize:11, color:'#6b7280', textTransform:'uppercase', marginBottom:8, fontWeight:600 }}>Description</div>
              <div style={{ fontSize:13, lineHeight:1.6, color:'var(--slate-200)' }}>
                {selectedRule.description || 'No description available.'}
              </div>
            </div>

            <Divider style={{ marginBottom:16 }} />

            <div>
              <div style={{ fontSize:11, color:'#6b7280', textTransform:'uppercase', marginBottom:8, fontWeight:600 }}>When This Rule Triggers (Logic Summary)</div>
              <div style={{ fontSize:12, lineHeight:1.7, color:'var(--slate-300)', background:'var(--alpha-01)', border:'1px solid var(--alpha-05)', borderRadius:8, padding:'16px' }}>
                {getRuleLogic(selectedRule)}
              </div>
            </div>
          </div>
        </Modal>
      )}
    </div>
  )
}

// Helper to generate human-readable logic for each built-in rule
function getRuleLogic(rule: any): React.ReactNode {
  const logicMap: Record<string, string> = {
    'R001': 'Applicant age ≥ 46 AND ≤ 55',
    'R002': 'Applicant age ≥ 56',
    'R005': 'Tobacco status = current user (cigarettes, beedis, gutka, chewing tobacco)',
    'R010': 'BMI ≥ 30 AND < 35 (Obese Class I)',
    'R011': 'BMI ≥ 35 (Obese Class II+)',
    'R015': 'Diabetes type = Type 2 (non-insulin dependent) → APS required',
    'R016': 'Diabetes type = Type 1 (insulin dependent) → APS required',
    'R020': 'Cardiac event (MI, CABG, stent) within last 2 years → APS required',
    'R021': 'Cardiac event 2–5 years ago → APS required',
    'R022': 'Cardiac event > 5 years ago with good recovery → APS required',
    'R025': 'Systolic BP 140–159 OR Diastolic BP 90–99 (Stage 2 Hypertension)',
    'R026': 'Systolic BP ≥ 160 OR Diastolic BP ≥ 100 (Uncontrolled) → APS required',
    'R030': 'History of stroke or TIA → APS required',
    'R031': 'Chronic kidney disease stage 3+ → APS required',
    'R032': 'Depression requiring inpatient hospitalization → APS required',
    'R033': 'Depression managed outpatient only',
    'R034': 'Epilepsy or recurrent seizure disorder → APS required',
    'R035': 'COPD / Emphysema → APS required',
    'R040': 'Alcohol consumption ≥ 22 drinks/week',
    'R045': 'Participation in hazardous hobbies/activities',
    'R050': 'Parent/sibling with CVD before age 60',
    'R051': 'Parent/sibling with stroke before age 65',
    'R052': 'First-degree family history of malignant cancer',
    'R053': 'First-degree family history of diabetes mellitus',
    'R060': 'Major traffic violation in last 3 years',
    'R061': 'At-fault accident in last 3 years',
    'R062': 'Current or recent driving license suspension',
    'R100': 'HIV positive → ABSOLUTE DECLINE (individual life products)',
    'R101': 'Liver cirrhosis → ABSOLUTE DECLINE',
    'R102': '2+ DUI/DWI convictions in last 5 years → ABSOLUTE DECLINE',
    'R103': 'Occupation class D (highest hazard) → ABSOLUTE DECLINE',
    'R104': 'Applicant age outside product eligible range → ABSOLUTE DECLINE',
  }
  return logicMap[rule.rule_id] || (
    <span style={{ color:'#6b7280' }}>
      Logic defined in engine. Rule ID: {rule.rule_id}, Category: {rule.category}.
      {rule.is_hard_stop && ' ⚠ This is a HARD STOP rule — auto-declines the case.'}
      {rule.aps_required && ' 📋 APS (Attending Physician Statement) required.'}
    </span>
  )
}

// ══════════════════════════════════════════════════════════════════════════════
// TAB 2 — Custom Rules list + manage
// ══════════════════════════════════════════════════════════════════════════════
function CustomRulesTab({ rules, loading, onRefresh }: {
  rules: CustomRule[]; loading: boolean; onRefresh: () => void
}) {
  const [search, setSearch]       = useState('')
  const [statusF, setStatusF]     = useState('All')
  const [selected, setSelected]   = useState<CustomRule|null>(null)
  const [transitioning, setTrans] = useState(false)
  const [newStatus, setNewStatus] = useState('')
  const [reason, setReason]       = useState('')
  const [deleting, setDeleting]   = useState(false)

  const filtered = rules.filter(r => {
    const q  = search.toLowerCase()
    const mQ = !q || (r.rule_name||'').toLowerCase().includes(q) || (r.rule_code||r.rule_id||'').toLowerCase().includes(q)
    const mS = statusF === 'All' || r.status === statusF
    return mQ && mS
  })

  const statuses = rules.map(r => r.status || 'DRAFT')

  const doTransition = async () => {
    if (!selected || !newStatus || !reason.trim()) { message.warning('Reason is required'); return }
    setTrans(true)
    try {
      const id = selected.id || selected.rule_id || selected.rule_code
      await api.post(`/custom-rules/${id}/workflow`, { new_status: newStatus, reason })
      message.success(`Status → ${newStatus}`); setSelected(null); setReason(''); onRefresh()
    } catch(e:any) { message.error(e?.response?.data?.detail || 'Transition failed') }
    finally { setTrans(false) }
  }

  const doDelete = async (rule: CustomRule) => {
    setDeleting(true)
    try {
      const id = rule.id || rule.rule_id || rule.rule_code
      await api.delete(`/custom-rules/${id}`)
      message.success('Rule deleted'); onRefresh()
    } catch(e:any) { message.error(e?.response?.data?.detail || 'Delete failed') }
    finally { setDeleting(false) }
  }

  const cols = [
    { title:Titled('Status','status'), dataIndex:'status', width:130,
      render:(v:string) => <Tag style={{ background:STATUS_COLOR[v]||'var(--slate-500)', color:'#fff', border:'none', fontSize:11 }}>
        {STATUS_EMOJI[v]||''} {v}
      </Tag> },
    { title:Titled('Code','rule_code'), dataIndex:'rule_code', width:110,
      render:(v:string, r:CustomRule) => <span style={{ fontFamily:'var(--font-mono,monospace)', color:'#00d4aa', fontWeight:600 }}>{v || r.rule_id}</span> },
    { title:Titled('Name','rule_name'), dataIndex:'rule_name' },
    { title:Titled('Category','category'), dataIndex:'category', width:110 },
    { title:Titled('Debits','debit_points'), dataIndex:'debit_points', width:70 },
    { title:Titled('Hard Stop','hard_stop'), dataIndex:'hard_stop', width:90, render:(v:boolean) => v ? <Tag color="error">YES</Tag> : '' },
    { title:Titled('Effective','effective_date'), dataIndex:'effective_date', width:110, render:(v:string) => v?.slice(0,10) || 'Immediate' },
    { title:'Actions', width:150,
      render:(_:any, r:CustomRule) => (
        <div style={{ display:'flex', gap:5 }}>
          <Button size="small" onClick={() => { setSelected(r); setNewStatus(WORKFLOW[r.status||'DRAFT']?.[0]||'') }}
            style={{ borderColor:'rgba(0,212,170,0.25)', color:'#00d4aa' }}>Manage</Button>
          {(r.status === 'DRAFT' || r.status === 'ARCHIVED') && (
            <Popconfirm title="Delete this rule?" onConfirm={() => doDelete(r)} okText="Delete" cancelText="No">
              <Button size="small" danger icon={<DeleteOutlined/>} loading={deleting}/>
            </Popconfirm>
          )}
        </div>
      )},
  ]

  return (
    <div>
      <div style={{ display:'grid', gridTemplateColumns:'repeat(5,1fr)', gap:12, marginBottom:20 }}>
        {[
          { label:'Total',     value:rules.length,                               color:'#00d4aa' },
          { label:'Draft',     value:statuses.filter(s=>s==='DRAFT').length,     color:'var(--slate-500)' },
          { label:'In Review', value:statuses.filter(s=>s==='IN_REVIEW').length, color:'#f59e0b' },
          { label:'Deployed',  value:statuses.filter(s=>s==='DEPLOYED').length,  color:'#22c55e' },
          { label:'Archived',  value:statuses.filter(s=>s==='ARCHIVED').length,  color:'#ef4444' },
        ].map(s => (
          <div key={s.label} style={{ background:'var(--alpha-025)', border:'1px solid var(--alpha-07)', borderRadius:10, padding:'12px 16px' }}>
            <div style={{ fontSize:18, fontWeight:700, color:s.color }}>{s.value}</div>
            <div style={{ fontSize:11, color:'#6b7280', marginTop:2 }}>{s.label}</div>
          </div>
        ))}
      </div>

      <div style={{ display:'flex', gap:10, marginBottom:16 }}>
        <Input prefix={<SearchOutlined style={{ color:'#6b7280' }}/>}
          placeholder="Search name or code…" value={search}
          onChange={e => setSearch(e.target.value)} style={{ maxWidth:280 }} allowClear/>
        <Select value={statusF} onChange={setStatusF} style={{ width:160 }}>
          <Option value="All">All statuses</Option>
          {STATUSES.map(s => <Option key={s} value={s}>{STATUS_EMOJI[s]} {s}</Option>)}
        </Select>
        <Button icon={<ReloadOutlined/>} onClick={onRefresh} loading={loading} style={{ marginLeft:'auto' }}/>
      </div>

      {loading ? <Spin/> : rules.length === 0 ? (
        <div style={{ color:'#6b7280', fontSize:13 }}>No custom rules yet. Use the <strong style={{ color:'var(--slate-200)' }}>Create Rule</strong> tab to add one.</div>
      ) : (
        <Table dataSource={filtered} columns={cols} rowKey={r => String(r.id||r.rule_id||r.rule_code||'')} size="small"
          pagination={{ pageSize:20, showSizeChanger:false }}/>
      )}

      {/* Manage Rule Modal */}
      <Modal
        title={<span style={{ color:'var(--slate-200)' }}>Manage — {selected?.rule_name}</span>}
        open={!!selected} onCancel={() => setSelected(null)} footer={null} width={560}
        styles={{ content:{ background:'var(--navy-800)', border:'1px solid var(--alpha-09)' }, header:{ background:'var(--navy-800)' } }}>
        {selected && (
          <div style={{ marginTop:16 }}>
            <div style={{ marginBottom:16 }}>
              <Tag style={{ background:STATUS_COLOR[selected.status||'DRAFT'], color:'#fff', border:'none' }}>
                {STATUS_EMOJI[selected.status||'DRAFT']} {selected.status}
              </Tag>
              <span style={{ fontSize:13, color:'var(--slate-400)', marginLeft:8 }}>
                {selected.rule_name} · v{selected.version||'1.0'}
              </span>
            </div>

            {(WORKFLOW[selected.status||'DRAFT']||[]).length > 0 && (
              <div style={{ ...card, marginBottom:16 }}>
                <div style={secTitle}>Change Status</div>
                <Select value={newStatus} onChange={setNewStatus} style={{ width:'100%', marginBottom:10 }}>
                  {(WORKFLOW[selected.status||'DRAFT']||[]).map(s =>
                    <Option key={s} value={s}>{STATUS_EMOJI[s]} {s}</Option>)}
                </Select>
                <Input placeholder="Reason for status change (required for audit log)"
                  value={reason} onChange={e => setReason(e.target.value)} style={{ marginBottom:10 }}/>
                <Button type="primary" loading={transitioning} onClick={doTransition} block>
                  Apply Transition
                </Button>
              </div>
            )}

            <div style={card}>
              <div style={secTitle}>Rule JSON</div>
              <pre style={{ fontSize:11, color:'var(--slate-400)', overflow:'auto', maxHeight:300, margin:0 }}>
                {JSON.stringify(selected, null, 2)}
              </pre>
            </div>
          </div>
        )}
      </Modal>
    </div>
  )
}

// ══════════════════════════════════════════════════════════════════════════════
// TAB 3 — Create Rule (condition builder)
// ══════════════════════════════════════════════════════════════════════════════
function CreateRuleTab({ customFields, onCreated }: { customFields: CustomField[]; onCreated: () => void }) {
  const allFields = [...new Set([...DEFAULT_FIELDS, ...customFields.map(f => f.field_name)])].sort()

  const [numConds, setNumConds]   = useState(1)
  const [conditions, setConds]    = useState<{field:string;op:string;value:string;search:string}[]>(
    [{ field: allFields[0]||'age', op:'>', value:'', search:'' }]
  )
  const [saving, setSaving]       = useState(false)
  const [ruleId, setRuleId]       = useState('')
  const [ruleName, setRuleName]   = useState('')
  const [version, setVersion]     = useState('1.0')
  const [category, setCategory]   = useState('CUSTOM')
  const [logic, setLogic]         = useState('AND')
  const [priority, setPriority]   = useState(100)
  const [desc, setDesc]           = useState('')
  const [prodCode, setProdCode]   = useState('')
  const [outcome, setOutcome]     = useState('REFER')
  const [debits, setDebits]       = useState(0)
  const [flatExtra, setFlatExtra] = useState(0)
  const [tableRat, setTableRat]   = useState(0)
  const [hardStop, setHardStop]   = useState(false)
  const [aps, setAps]             = useState(false)
  const [reason, setReason]       = useState('')
  const [effDate, setEff]         = useState('')
  const [expDate, setExp]         = useState('')

  const addCond = () => {
    if (numConds >= 10) return
    setNumConds(n => n+1)
    setConds(c => [...c, { field:allFields[0]||'age', op:'>', value:'', search:'' }])
  }
  const remCond = () => {
    if (numConds <= 1) return
    setNumConds(n => n-1)
    setConds(c => c.slice(0,-1))
  }
  const updateCond = (i:number, k:string, v:string) => {
    setConds(c => c.map((x,j) => j===i ? {...x,[k]:v} : x))
  }

  const save = async () => {
    const errs: string[] = []
    if (!ruleId.trim())   errs.push('Rule ID is required')
    if (!ruleName.trim()) errs.push('Rule Name is required')
    const parsedConds = conditions.slice(0, numConds).map((c,i) => {
      if (!c.value.trim()) { errs.push(`Condition ${i+1}: Value is required`); return null }
      let v: any = c.value.trim()
      if (!isNaN(Number(v))) v = Number(v)
      else if (v.includes(',')) v = v.split(',').map((x:string) => x.trim())
      return { field: c.field, operator: c.op, value: v }
    }).filter(Boolean)

    if (errs.length) { errs.forEach(e => message.error(e)); return }

    const condJson = parsedConds.length > 1
      ? { logic, conditions: parsedConds }
      : parsedConds[0] || {}

    const actionJson = {
      outcome, debit_points: debits,
      flat_extra:   flatExtra > 0 ? flatExtra : null,
      table_rating: tableRat  > 0 ? tableRat  : null,
      hard_stop: hardStop, reason: reason.trim() || null,
    }

    setSaving(true)
    try {
      await api.post('/custom-rules', {
        rule_id:        ruleId.trim().toUpperCase(),
        rule_name:      ruleName.trim(),
        rule_code:      ruleId.trim().toUpperCase(),
        version:        version.trim() || '1.0',
        category, priority,
        description:    desc.trim() || null,
        product_code:   prodCode.trim() || null,
        condition_logic:logic,
        debit_points:   debits,
        hard_stop:      hardStop,
        requires_aps:   aps,
        effective_date: effDate || null,
        expire_date:    expDate || null,
        conditions:     condJson,
        action:         actionJson,
        status:         'DRAFT',
      })
      message.success(`Rule ${ruleId.toUpperCase()} saved as DRAFT`)
      onCreated()
    } catch(e:any) { message.error(e?.response?.data?.detail || 'Save failed') }
    finally { setSaving(false) }
  }

  return (
    <div style={{ maxWidth:900 }}>
      <div style={{ fontSize:13, color:'#6b7280', marginBottom:16 }}>
        Build a rule with conditions and actions. Rules run after the built-in library.
      </div>

      {/* Identity */}
      <div style={card}>
        <div style={secTitle}>Rule Identity</div>
        <div style={{ display:'grid', gridTemplateColumns:'2fr 2fr 1fr', gap:12, marginBottom:12 }}>
          <div>
            <div style={{ fontSize:12, color:'#6b7280', marginBottom:4 }}>Rule ID *</div>
            <Input value={ruleId} onChange={e => setRuleId(e.target.value)} placeholder="e.g. CUST001"
              style={{ fontFamily:'var(--font-mono,monospace)', textTransform:'uppercase' }}/>
          </div>
          <div>
            <div style={{ fontSize:12, color:'#6b7280', marginBottom:4 }}>Rule Name *</div>
            <Input value={ruleName} onChange={e => setRuleName(e.target.value)} placeholder="e.g. High BMI Refer"/>
          </div>
          <div>
            <div style={{ fontSize:12, color:'#6b7280', marginBottom:4 }}>Version</div>
            <Input value={version} onChange={e => setVersion(e.target.value)} placeholder="1.0"/>
          </div>
        </div>
        <div style={{ display:'grid', gridTemplateColumns:'1fr 1fr 1fr', gap:12, marginBottom:12 }}>
          <div>
            <div style={{ fontSize:12, color:'#6b7280', marginBottom:4 }}>Category</div>
            <Select value={category} onChange={setCategory} style={{ width:'100%' }} placeholder="Select category…">
              {CATEGORIES.map(c => <Option key={c} value={c}>{c}</Option>)}
            </Select>
          </div>
          <div>
            <div style={{ fontSize:12, color:'#6b7280', marginBottom:4 }}>Condition Logic</div>
            <Select value={logic} onChange={setLogic} style={{ width:'100%' }} placeholder="Select logic…">
              <Option value="AND">AND — all must match</Option>
              <Option value="OR">OR — any must match</Option>
            </Select>
          </div>
          <div>
            <div style={{ fontSize:12, color:'#6b7280', marginBottom:4 }}>Priority</div>
            <InputNumber value={priority} onChange={v => setPriority(v||100)} min={1} max={9999} style={{ width:'100%' }} placeholder="e.g. 100"/>
          </div>
        </div>
        <div style={{ marginBottom:12 }}>
          <div style={{ fontSize:12, color:'#6b7280', marginBottom:4 }}>Description (optional)</div>
          <Input value={desc} onChange={e => setDesc(e.target.value)} placeholder="Brief description of when this rule fires"/>
        </div>
        <div>
          <div style={{ fontSize:12, color:'#6b7280', marginBottom:4 }}>Product Code (blank = all products)</div>
          <Input value={prodCode} onChange={e => setProdCode(e.target.value)} placeholder="e.g. IND-TERM-20 (blank = applies to all products)" style={{ maxWidth:280 }}/>
        </div>
      </div>

      {/* Conditions */}
      <div style={card}>
        <div style={{ display:'flex', alignItems:'center', justifyContent:'space-between', marginBottom:14 }}>
          <div style={{ ...secTitle, marginBottom:0 }}>
            Conditions <span style={{ color:'#4b5563', fontWeight:400, textTransform:'none', letterSpacing:0 }}>
              ({numConds} row{numConds>1?'s':''} · max 10)
            </span>
          </div>
          <div style={{ display:'flex', gap:8 }}>
            <Button icon={<PlusOutlined/>} onClick={addCond} disabled={numConds>=10}
              style={{ borderColor:'rgba(0,212,170,0.25)', color:'#00d4aa' }}>Add Condition</Button>
            <Button onClick={remCond} disabled={numConds<=1} style={{ color:'#6b7280' }}>Remove Last</Button>
          </div>
        </div>

        <div style={{ display:'grid', gridTemplateColumns:'160px 1fr 130px 1fr', gap:8, marginBottom:6 }}>
          <div style={{ fontSize:11, color:'#6b7280' }}>🔍 Search field</div>
          <div style={{ fontSize:11, color:'#6b7280' }}>Field</div>
          <div style={{ fontSize:11, color:'#6b7280' }}>Operator</div>
          <div style={{ fontSize:11, color:'#6b7280' }}>Value</div>
        </div>

        {conditions.slice(0, numConds).map((c, i) => {
          const filteredFields = c.search
            ? allFields.filter(f => f.toLowerCase().includes(c.search.toLowerCase()))
            : allFields
          return (
            <div key={i} style={{ display:'grid', gridTemplateColumns:'160px 1fr 130px 1fr', gap:8, marginBottom:8 }}>
              <Input value={c.search} onChange={e => updateCond(i,'search',e.target.value)}
                placeholder="type to filter…" size="small"
                prefix={<SearchOutlined style={{ color:'#6b7280', fontSize:11 }}/>}/>
              <Select value={filteredFields.includes(c.field)?c.field:filteredFields[0]}
                onChange={v => updateCond(i,'field',v)} size="small"
                style={{ fontFamily:'var(--font-mono,monospace)' }}>
                {filteredFields.map(f => <Option key={f} value={f}>{f}</Option>)}
              </Select>
              <Select value={c.op} onChange={v => updateCond(i,'op',v)} size="small">
                {OPERATORS.map(o => <Option key={o} value={o}>{o}</Option>)}
              </Select>
              <Input value={c.value} onChange={e => updateCond(i,'value',e.target.value)}
                placeholder="e.g. 35" size="small"/>
            </div>
          )
        })}
      </div>

      {/* Actions */}
      <div style={card}>
        <div style={secTitle}>Actions</div>
        <div style={{ display:'grid', gridTemplateColumns:'1fr 1fr 1fr', gap:12, marginBottom:12 }}>
          <div>
            <div style={{ fontSize:12, color:'#6b7280', marginBottom:4 }}>Outcome</div>
            <Select value={outcome} onChange={setOutcome} style={{ width:'100%' }} placeholder="Select outcome…">
              {OUTCOMES.map(o => <Option key={o} value={o}>{o}</Option>)}
            </Select>
          </div>
          <div>
            <div style={{ fontSize:12, color:'#6b7280', marginBottom:4 }}>Debit Points</div>
            <InputNumber value={debits} onChange={v => setDebits(v||0)} min={0} max={999} style={{ width:'100%' }} placeholder="e.g. 50"/>
          </div>
          <div>
            <div style={{ fontSize:12, color:'#6b7280', marginBottom:4 }}>Flat Extra ($/K/yr)</div>
            <InputNumber value={flatExtra} onChange={v => setFlatExtra(v||0)} min={0} max={20} step={0.5} style={{ width:'100%' }} placeholder="e.g. 2.5"/>
          </div>
          <div>
            <div style={{ fontSize:12, color:'#6b7280', marginBottom:4 }}>Table Rating</div>
            <Select value={tableRat} onChange={setTableRat} style={{ width:'100%' }} placeholder="Select table rating…">
              {TABLE_RATINGS.map(t => <Option key={t} value={t}>{t}</Option>)}
            </Select>
          </div>
          <div style={{ display:'flex', flexDirection:'column', gap:10, paddingTop:20 }}>
            <label style={{ display:'flex', alignItems:'center', gap:8, fontSize:13, color:'var(--slate-400)', cursor:'pointer' }}>
              <input type="checkbox" checked={hardStop} onChange={e => setHardStop(e.target.checked)}/>
              Hard Stop (instant decline)
            </label>
            <label style={{ display:'flex', alignItems:'center', gap:8, fontSize:13, color:'var(--slate-400)', cursor:'pointer' }}>
              <input type="checkbox" checked={aps} onChange={e => setAps(e.target.checked)}/>
              Requires APS
            </label>
          </div>
        </div>
        <div>
          <div style={{ fontSize:12, color:'#6b7280', marginBottom:4 }}>Reason / Message</div>
          <Input value={reason} onChange={e => setReason(e.target.value)}
            placeholder="e.g. BMI exceeds maximum threshold for STP"/>
        </div>
      </div>

      {/* Validity */}
      <div style={card}>
        <div style={secTitle}>Validity Period</div>
        <div style={{ display:'grid', gridTemplateColumns:'1fr 1fr', gap:16 }}>
          <div>
            <div style={{ fontSize:12, color:'#6b7280', marginBottom:4 }}>Effective Date</div>
            <Input type="date" value={effDate} onChange={e => setEff(e.target.value)}/>
          </div>
          <div>
            <div style={{ fontSize:12, color:'#6b7280', marginBottom:4 }}>Expire Date <span style={{ color:'#4b5563' }}>(blank = never)</span></div>
            <Input type="date" value={expDate} onChange={e => setExp(e.target.value)}/>
          </div>
        </div>
      </div>

      <Button type="primary" loading={saving} onClick={save} size="large" block style={{ height:44, fontWeight:600 }}>
        ✅ Save Rule as DRAFT
      </Button>
    </div>
  )
}

// ══════════════════════════════════════════════════════════════════════════════
// TAB 4 — Assign to Product (Rules + Bundles sub-tabs)
// ══════════════════════════════════════════════════════════════════════════════

// ── BundleManagerModal — create/edit bundles with rule selection ──────────────
function BundleManagerModal({ open, onClose, onSaved }: {
  open: boolean; onClose: () => void; onSaved: () => void
}) {
  const [bundles, setBundles]       = useState<any[]>([])
  const [loading, setLoading]       = useState(false)
  const [editing, setEditing]       = useState<any|null>(null)   // null = create mode
  const [bName, setBName]           = useState('')
  const [bDesc, setBDesc]           = useState('')
  const [bActive, setBActive]       = useState(true)
  const [bundleRules, setBundleRules] = useState<any[]>([])      // rules in the bundle being edited
  const [libRules, setLibRules]     = useState<any[]>([])
  const [custRules, setCustRules]   = useState<any[]>([])
  const [loadingRules, setLoadingRules] = useState(false)
  const [saving, setSaving]         = useState(false)
  const [ruleSearch, setRuleSearch] = useState('')
  const [ruleTab, setRuleTab]       = useState('library')
  const [adding, setAdding]         = useState(false)
  const [deleting, setDeleting]     = useState(false)

  const loadBundles = async () => {
    setLoading(true)
    try { const r = await bundlesAPI.list(); setBundles(Array.isArray(r.data) ? r.data : []) }
    catch { setBundles([]) }
    finally { setLoading(false) }
  }

  const loadRules = async () => {
    setLoadingRules(true)
    try {
      const [libRes, custRes] = await Promise.all([api.get('/rules/library'), api.get('/custom-rules')])
      setLibRules(Array.isArray(libRes.data) ? libRes.data : [])
      setCustRules(Array.isArray(custRes.data) ? custRes.data : [])
    } catch {}
    finally { setLoadingRules(false) }
  }

  useEffect(() => { if (open) { loadBundles(); loadRules(); setEditing(null); setBundleRules([]) } }, [open])

  const startCreate = () => { setEditing({}); setBName(''); setBDesc(''); setBActive(true); setBundleRules([]) }

  const startEdit = async (bundle: any) => {
    setEditing(bundle)
    setBName(bundle.bundle_name)
    setBDesc(bundle.description || '')
    setBActive(bundle.is_active)
    try { const r = await bundlesAPI.get(bundle.id); setBundleRules(r.data.rules || []) }
    catch { setBundleRules([]) }
  }

  const saveBundle = async () => {
    if (!bName.trim()) { message.warning('Bundle name is required'); return }
    setSaving(true)
    try {
      if (editing?.id) {
        await bundlesAPI.update(editing.id, { bundle_name: bName.trim(), description: bDesc.trim() || null, is_active: bActive })
        message.success('Bundle updated')
      } else {
        await bundlesAPI.create({ bundle_name: bName.trim(), description: bDesc.trim() || null, is_active: bActive })
        message.success('Bundle created')
      }
      onSaved(); loadBundles(); setEditing(null)
    } catch(e:any) { message.error(e?.response?.data?.detail || 'Save failed') }
    finally { setSaving(false) }
  }

  const deleteBundle = async (id: string) => {
    setDeleting(true)
    try { await bundlesAPI.remove(id); message.success('Bundle deleted'); loadBundles(); onSaved() }
    catch(e:any) { message.error(e?.response?.data?.detail || 'Delete failed') }
    finally { setDeleting(false) }
  }

  const addRuleToBundle = async (ruleId: string, sourceType: string) => {
    if (!editing?.id) return
    setAdding(true)
    try {
      await bundlesAPI.addRules(editing.id, [{ rule_id: ruleId, source_type: sourceType, sort_order: 0 }])
      const r = await bundlesAPI.get(editing.id); setBundleRules(r.data.rules || [])
      message.success('Rule added')
    } catch(e:any) { message.error(e?.response?.data?.detail || 'Add failed') }
    finally { setAdding(false) }
  }

  const removeRuleFromBundle = async (ruleId: string, sourceType: string) => {
    if (!editing?.id) return
    try {
      await bundlesAPI.removeRule(editing.id, ruleId, sourceType)
      const r = await bundlesAPI.get(editing.id); setBundleRules(r.data.rules || [])
      message.success('Rule removed')
    } catch(e:any) { message.error(e?.response?.data?.detail || 'Remove failed') }
  }

  // Available rules not yet in this bundle
  const bundleRuleKeys = new Set(bundleRules.map(r => `${r.source_type}:${r.rule_id}`))
  const q = ruleSearch.toLowerCase()
  const availLib = libRules.filter(r => !bundleRuleKeys.has(`LIBRARY:${r.rule_id}`) && (!q || (r.rule_id||'').toLowerCase().includes(q) || (r.rule_name||'').toLowerCase().includes(q)))
  const availCust = custRules.filter(r => !bundleRuleKeys.has(`CUSTOM:${r.rule_code||r.rule_id}`) && (!q || (r.rule_name||'').toLowerCase().includes(q) || (r.rule_code||r.rule_id||'').toLowerCase().includes(q)))

  const bundleCols = [
    { title:Titled('Bundle Name','bundle_name'), dataIndex:'bundle_name', render:(v:string) => <span style={{ fontWeight:600 }}>{v}</span> },
    { title:Titled('Rules','rule_count'), dataIndex:'rule_count', width:80, render:(v:number) => <Tag>{v} rules</Tag> },
    { title:Titled('Status','is_active'), dataIndex:'is_active', width:90, render:(v:boolean) => v ? <Tag color="green">Active</Tag> : <Tag>Inactive</Tag> },
    { title:'Actions', width:180, render:(_:any, r:any) => (
      <Space size="small">
        <Button size="small" onClick={() => startEdit(r)} style={{ borderColor:'rgba(0,212,170,0.25)', color:'#00d4aa' }}>Edit</Button>
        <Popconfirm title="Delete this bundle?" onConfirm={() => deleteBundle(r.id)} okText="Delete" cancelText="Cancel">
          <Button size="small" danger icon={<DeleteOutlined/>} loading={deleting}/>
        </Popconfirm>
      </Space>
    )},
  ]

  return (
    <Modal
      title={<span style={{ color:'var(--slate-200)' }}>{editing?.id ? `Edit Bundle — ${bName}` : editing === null ? 'Manage Rule Bundles' : 'New Bundle'}</span>}
      open={open} onCancel={onClose} footer={null} width={editing !== null && editing?.id ? 860 : 640}
      styles={{ content:{ background:'var(--navy-800)', border:'1px solid var(--alpha-09)' }, header:{ background:'var(--navy-800)' } }}>

      {editing === null ? (
        /* ── List view ─────────────────────────────────────────────────────── */
        <div style={{ marginTop:16 }}>
          <div style={{ display:'flex', justifyContent:'space-between', marginBottom:16 }}>
            <span style={{ fontSize:13, color:'#6b7280' }}>{bundles.length} bundle{bundles.length!==1?'s':''}</span>
            <Button type="primary" icon={<PlusOutlined/>} onClick={startCreate}>Create Bundle</Button>
          </div>
          {loading ? <Spin/> : (
            <Table dataSource={bundles} columns={bundleCols} rowKey="id" size="small" pagination={false}/>
          )}
        </div>
      ) : (
        /* ── Edit / Create view ─────────────────────────────────────────────── */
        <div style={{ marginTop:16 }}>
          {/* Bundle header */}
          <div style={card}>
            <div style={secTitle}>Bundle Details</div>
            <div style={{ display:'grid', gridTemplateColumns: editing.id ? '2fr 1fr auto' : '2fr 1fr', gap:12 }}>
              <div>
                <div style={{ fontSize:12, color:'#6b7280', marginBottom:4 }}>Name *</div>
                <Input value={bName} onChange={e => setBName(e.target.value)} placeholder="e.g. Standard UW Bundle"/>
              </div>
              <div>
                <div style={{ fontSize:12, color:'#6b7280', marginBottom:4 }}>Description</div>
                <Input value={bDesc} onChange={e => setBDesc(e.target.value)} placeholder="Optional description"/>
              </div>
              <div style={{ display:'flex', flexDirection:'column', alignItems:'center', justifyContent:'center' }}>
                <div style={{ fontSize:12, color:'#6b7280', marginBottom:4 }}>Active</div>
                <Switch checked={bActive} onChange={setBActive}/>
              </div>
            </div>
          </div>

          {editing.id && (
            <>
              {/* Rules in bundle */}
              <div style={card}>
                <div style={{ ...secTitle, display:'flex', justifyContent:'space-between' }}>
                  <span>Rules in Bundle ({bundleRules.length})</span>
                </div>
                {bundleRules.length === 0 ? (
                  <div style={{ fontSize:13, color:'#6b7280' }}>No rules in this bundle yet. Select rules below to add.</div>
                ) : (
                  <Table size="small" pagination={false} dataSource={bundleRules.map((r,i) => ({...r, _key:`${r.source_type}:${r.rule_id}`, _i:i}))}
                    rowKey="_key"
                    columns={[
                      { title:'Rule ID', dataIndex:'rule_id', width:120, render:(v:string) => <span style={{ fontFamily:'var(--font-mono,monospace)', color:'#00d4aa', fontWeight:600 }}>{v}</span> },
                      { title:'Source', dataIndex:'source_type', width:100, render:(v:string) => <Tag color={v==='LIBRARY'?'blue':'purple'}>{v==='LIBRARY'?'📚 Library':'⚡ Custom'}</Tag> },
                      { title:'Order', dataIndex:'sort_order', width:70 },
                      { title:'', width:60, render:(_:any, r:any) => (
                        <Popconfirm title="Remove from bundle?" onConfirm={() => removeRuleFromBundle(r.rule_id, r.source_type)} okText="Remove" cancelText="Cancel">
                          <Button size="small" danger icon={<DeleteOutlined/>}/>
                        </Popconfirm>
                      )},
                    ]}
                  />
                )}
              </div>

              {/* Add rules */}
              <div style={card}>
                <div style={secTitle}>Add Rules</div>
                <Input prefix={<SearchOutlined style={{ color:'#6b7280' }}/>}
                  placeholder="Search rules…" value={ruleSearch}
                  onChange={e => setRuleSearch(e.target.value)} style={{ maxWidth:300, marginBottom:12 }} allowClear/>
                <Tabs size="small" activeKey={ruleTab} onChange={setRuleTab} items={[
                  { key:'library', label:`📚 Library (${availLib.length})`,
                    children: loadingRules ? <Spin/> : (
                      <Table size="small" pagination={{ pageSize:8, showSizeChanger:false }}
                        dataSource={availLib} rowKey="rule_id"
                        columns={[
                          { title:'Rule ID', dataIndex:'rule_id', width:110, render:(v:string) => <span style={{ fontFamily:'var(--font-mono,monospace)', color:'#00d4aa' }}>{v}</span> },
                          { title:'Name', dataIndex:'rule_name' },
                          { title:'Category', dataIndex:'category', width:100 },
                          { title:'Debits', dataIndex:'debit_points', width:70 },
                          { title:'', width:60, render:(_:any,r:any) => <Button size="small" icon={<PlusOutlined/>} loading={adding} onClick={() => addRuleToBundle(r.rule_id,'LIBRARY')}/> },
                        ]}
                      />
                    )},
                  { key:'custom', label:`⚡ Custom (${availCust.length})`,
                    children: loadingRules ? <Spin/> : (
                      <Table size="small" pagination={{ pageSize:8, showSizeChanger:false }}
                        dataSource={availCust} rowKey={r => r.rule_code || r.rule_id}
                        columns={[
                          { title:'Rule Code', dataIndex:'rule_code', width:110, render:(v:string,r:any) => <span style={{ fontFamily:'var(--font-mono,monospace)', color:'#00d4aa' }}>{v || r.rule_id}</span> },
                          { title:'Name', dataIndex:'rule_name' },
                          { title:'Category', dataIndex:'category', width:100 },
                          { title:'', width:60, render:(_:any,r:any) => <Button size="small" icon={<PlusOutlined/>} loading={adding} onClick={() => addRuleToBundle(r.rule_code||r.rule_id,'CUSTOM')}/> },
                        ]}
                      />
                    )},
                ]}/>
              </div>
            </>
          )}

          <div style={{ display:'flex', gap:10, justifyContent:'flex-end' }}>
            <Button onClick={() => setEditing(null)}>Cancel</Button>
            <Button type="primary" loading={saving} onClick={saveBundle}>
              {editing.id ? 'Save Changes' : 'Create Bundle'}
            </Button>
          </div>
        </div>
      )}
    </Modal>
  )
}


// ── RulesSubTab — existing rule-by-rule assignment (extracted from old AssignToProductTab) ──
function RulesSubTab({ products, selProd, setSelProd, assigned, setAssigned, loading, setLoading }: {
  products: any[]; selProd: string; setSelProd: (v:string)=>void
  assigned: any[]; setAssigned: (v:any[])=>void; loading: boolean; setLoading: (v:boolean)=>void
}) {
  const [libraryRules, setLibraryRules] = useState<any[]>([])
  const [customRules, setCustomRules]   = useState<any[]>([])
  const [selectedKeys, setSelectedKeys] = useState<React.Key[]>([])
  const [enabled, setEnabled]           = useState(true)
  const [replace, setReplace]           = useState(false)
  const [loadingRules, setLoadingRules] = useState(false)
  const [assigning, setAssigning]       = useState(false)
  const [search, setSearch]             = useState('')
  const [catFilter, setCatFilter]       = useState('All')

  const loadAssigned = (code: string) => {
    setLoading(true)
    api.get(`/products/${code}/rules`)
      .then(r => setAssigned(Array.isArray(r.data) ? r.data : []))
      .catch(() => setAssigned([]))
      .finally(() => setLoading(false))
  }

  useEffect(() => { if (selProd) loadAssigned(selProd) }, [selProd])

  const loadAvailableRules = async () => {
    setLoadingRules(true)
    try {
      const [libRes, custRes] = await Promise.all([api.get('/rules/library'), api.get('/custom-rules')])
      setLibraryRules(Array.isArray(libRes.data) ? libRes.data : [])
      setCustomRules(Array.isArray(custRes.data) ? custRes.data : [])
    } catch {}
    finally { setLoadingRules(false) }
  }

  useEffect(() => { loadAvailableRules() }, [])

  const allRules = useMemo(() => {
    const lib = libraryRules.map(r => ({ ...r, source:'📚 Library', _type:'library', debit_points:r.debits, hard_stop:r.is_hard_stop }))
    const cust = customRules.map(r => ({ ...r, rule_id:r.rule_code||r.rule_id, source:'⚡ Custom', _type:'custom' }))
    return [...lib, ...cust]
  }, [libraryRules, customRules])

  const filteredRules = useMemo(() => {
    const q = search.toLowerCase()
    return allRules.filter(r => {
      const mQ = !q || (r.rule_id||'').toLowerCase().includes(q) || (r.rule_name||'').toLowerCase().includes(q) || (r.category||'').toLowerCase().includes(q)
      const mC = catFilter === 'All' || r.category === catFilter
      return mQ && mC
    })
  }, [allRules, search, catFilter])

  const assignedIds = new Set(assigned.map((r:any) => r.rule_id))
  const selectableRules = filteredRules.filter(r => !assignedIds.has(r.rule_id))
  const categories = ['All', ...Array.from(new Set(allRules.map(r => r.category))).sort()]

  const assign = async () => {
    if (selectedKeys.length === 0) { message.warning('Select at least one rule'); return }
    setAssigning(true)
    try {
      await api.post(`/products/${selProd}/rules/assign/bulk`, {
        rule_ids: selectedKeys as string[], is_enabled: enabled, replace,
      })
      message.success(`${selectedKeys.length} rule(s) assigned to ${selProd}`)
      setSelectedKeys([]); loadAssigned(selProd); loadAvailableRules()
    } catch(e:any) { message.error(e?.response?.data?.detail || 'Assign failed') }
    finally { setAssigning(false) }
  }

  const toggleEnabled = async (code: string, rule_id: string, v: boolean) => {
    try { await api.put(`/products/${code}/rules/${rule_id}`, { is_enabled: v }); loadAssigned(code) }
    catch(e:any) { message.error(e?.response?.data?.detail || 'Update failed') }
  }

  const removeAssigned = async (code: string, ruleId: string) => {
    try { await api.delete(`/products/${code}/rules/${ruleId}`); loadAssigned(code) }
    catch(e:any) { message.error(e?.response?.data?.detail || 'Remove failed') }
  }

  const assignedCols = [
    { title:Titled('Rule ID','rule_id'), dataIndex:'rule_id', width:120, render:(v:string) => <span style={{ fontFamily:'var(--font-mono,monospace)', color:'#00d4aa' }}>{v}</span> },
    { title:Titled('Rule Name','rule_name'), dataIndex:'rule_name', render:(v:string) => v || '—' },
    { title:Titled('Category','category'), dataIndex:'category', width:110 },
    { title:Titled('Debits','debit_points'), dataIndex:'debit_points', width:80 },
    { title:Titled('Hard Stop','hard_stop'), dataIndex:'hard_stop', width:90, render:(v:boolean) => v ? <Tag color="error">YES</Tag> : '' },
    { title:Titled('Enabled','is_enabled'), dataIndex:'is_enabled', width:110, render:(v:boolean,r:any) => (
      <Switch checked={v} onChange={c => toggleEnabled(selProd, r.rule_id, c)}/>
    )},
    { title:'', width:60, render:(_:any,r:any) => (
      <Popconfirm title="Remove?" onConfirm={() => removeAssigned(selProd, r.rule_id)} okText="Remove" cancelText="Cancel">
        <Button size="small" danger icon={<DeleteOutlined/>}/>
      </Popconfirm>
    )},
  ]

  const selectCols = [
    { title:Titled('Rule ID','rule_id'), dataIndex:'rule_id', width:100, render:(v:string) => <span style={{ fontFamily:'var(--font-mono,monospace)', color:'#00d4aa', fontWeight:600 }}>{v}</span> },
    { title:Titled('Rule Name','rule_name'), dataIndex:'rule_name' },
    { title:Titled('Category','category'), dataIndex:'category', width:120 },
    { title:Titled('Source','source'), dataIndex:'source', width:110 },
    { title:Titled('Debits','debit_points'), dataIndex:'debit_points', width:80 },
    { title:Titled('Hard Stop','hard_stop'), dataIndex:'hard_stop', width:90, render:(v:boolean) => v ? <Tag color="error">🔴</Tag> : '' },
  ]

  return (
    <div>
      <div style={card}>
        <div style={secTitle}>Currently Assigned — {selProd} ({assigned.length} rules)</div>
        {loading ? <Spin/> : assigned.length === 0
          ? <div style={{ color:'#6b7280', fontSize:13 }}>No rules assigned to {selProd} yet.</div>
          : <Table dataSource={assigned} columns={assignedCols} rowKey="rule_id" size="small" pagination={false}/>
        }
      </div>

      <div style={card}>
        <div style={secTitle}>Available Rules — {selectableRules.length} selectable</div>
        <div style={{ display:'flex', gap:10, marginBottom:16, flexWrap:'wrap' }}>
          <Input prefix={<SearchOutlined style={{ color:'#6b7280' }}/>}
            placeholder="Search rule ID, name, category…" value={search}
            onChange={e => setSearch(e.target.value)} style={{ maxWidth:300 }} allowClear/>
          <Select value={catFilter} onChange={setCatFilter} style={{ width:160 }}>
            {categories.map(c => <Option key={c} value={c}>{c}</Option>)}
          </Select>
          <span style={{ fontSize:12, color:'#6b7280', alignSelf:'center', marginLeft:'auto' }}>
            {selectedKeys.length} selected · {assignedIds.size} already assigned
          </span>
        </div>

        {loadingRules ? <Spin/> : selectableRules.length === 0 ? (
          <div style={{ color:'#6b7280', fontSize:13, textAlign:'center', padding:24 }}>
            {allRules.length === 0 ? 'No rules loaded.' : assignedIds.size === allRules.length
              ? 'All rules already assigned.' : 'No rules match your filters.'}
          </div>
        ) : (
          <Table dataSource={selectableRules} columns={selectCols} rowKey="rule_id" size="small"
            pagination={{ pageSize:15, showSizeChanger:false }}
            rowSelection={{ selectedRowKeys: selectedKeys, onChange: setSelectedKeys }}
            locale={{ emptyText:'No rules match your filters' }}/>
        )}

        {selectedKeys.length > 0 && (
          <div style={{ marginTop:16, display:'flex', gap:12, alignItems:'center', flexWrap:'wrap' }}>
            <div style={{ display:'flex', gap:20, fontSize:13, color:'var(--slate-400)' }}>
              <label style={{ display:'flex', alignItems:'center', gap:8, cursor:'pointer' }}>
                <input type="checkbox" checked={enabled} onChange={e => setEnabled(e.target.checked)}/>Enable rules immediately
              </label>
              <label style={{ display:'flex', alignItems:'center', gap:8, cursor:'pointer' }}>
                <input type="checkbox" checked={replace} onChange={e => setReplace(e.target.checked)}/>Replace existing assignments
              </label>
            </div>
            <Button type="primary" icon={<LinkOutlined/>} loading={assigning} onClick={assign}>
              Assign {selectedKeys.length} Rule{selectedKeys.length>1?'s':''}
            </Button>
          </div>
        )}
      </div>
    </div>
  )
}


// ── BundlesSubTab — one-click bundle assignment ────────────────────────────────
function BundlesSubTab({ products, selProd }: {
  products: any[]; selProd: string
}) {
  const [bundles, setBundles]         = useState<any[]>([])
  const [loading, setLoading]         = useState(false)
  const [selectedBundle, setSelBundle] = useState<string|null>(null)
  const [assigning, setAssigning]     = useState(false)
  const [replace, setReplace]         = useState(false)
  const [enabled, setEnabled]         = useState(true)
  const [modalOpen, setModalOpen]     = useState(false)
  const [search, setSearch]           = useState('')

  const loadBundles = async () => {
    setLoading(true)
    try { const r = await bundlesAPI.list(); setBundles(Array.isArray(r.data) ? r.data : []) }
    catch { setBundles([]) }
    finally { setLoading(false) }
  }

  useEffect(() => { loadBundles() }, [])

  const filtered = bundles.filter(b => {
    const q = search.toLowerCase()
    return !q || b.bundle_name.toLowerCase().includes(q) || (b.description||'').toLowerCase().includes(q)
  })

  const assignBundle = async () => {
    if (!selectedBundle) { message.warning('Select a bundle'); return }
    if (!selProd) { message.warning('Select a product first'); return }
    setAssigning(true)
    try {
      const r = await bundlesAPI.assign(selectedBundle, {
        product_code: selProd, replace_existing: replace, is_enabled: enabled,
      })
      message.success(r.data.message || 'Bundle assigned')
      setSelBundle(null)
    } catch(e:any) { message.error(e?.response?.data?.detail || 'Assign failed') }
    finally { setAssigning(false) }
  }

  const bundleCols = [
    { title:Titled('Bundle Name','bundle_name'), dataIndex:'bundle_name', render:(v:string) => <span style={{ fontWeight:600 }}>{v}</span> },
    { title:Titled('Description','description'), dataIndex:'description', render:(v:string) => v || <span style={{ color:'#4b5563' }}>—</span> },
    { title:Titled('Rules','rule_count'), dataIndex:'rule_count', width:90,
      render:(v:number) => <Tag color="blue">{v} rule{v===1?'':'s'}</Tag> },
    { title:Titled('Status','is_active'), dataIndex:'is_active', width:80,
      render:(v:boolean) => v ? <Tag color="green">Active</Tag> : <Tag>Inactive</Tag> },
  ]

  return (
    <div>
      <div style={{ display:'flex', justifyContent:'space-between', alignItems:'center', marginBottom:16 }}>
        <div>
          <div style={{ fontSize:13, color:'var(--slate-300)' }}>
            Assign a named bundle of rules to <strong style={{ color:'#00d4aa' }}>{selProd || '—'}</strong> in one click.
          </div>
          <div style={{ fontSize:12, color:'#6b7280', marginTop:2 }}>
            {bundles.length} bundle{bundles.length!==1?'s':''} available · Click <em>Manage Bundles</em> to create or edit bundles.
          </div>
        </div>
        <Button icon={<SettingOutlined/>} onClick={() => setModalOpen(true)}
          style={{ borderColor:'rgba(0,212,170,0.25)', color:'#00d4aa' }}>
          Manage Bundles
        </Button>
      </div>

      <div style={card}>
        <div style={{ display:'flex', gap:10, alignItems:'center', marginBottom:12 }}>
          <Input prefix={<SearchOutlined style={{ color:'#6b7280' }}/>}
            placeholder="Search bundles…" value={search}
            onChange={e => setSearch(e.target.value)} style={{ maxWidth:280 }} allowClear/>
          <span style={{ fontSize:12, color:'#6b7280', marginLeft:'auto' }}>
            {filtered.length} bundle{filtered.length!==1?'s':''} shown
          </span>
        </div>
        {loading ? <Spin/> : (
          <Table dataSource={filtered} columns={bundleCols} rowKey="id" size="small"
            pagination={false}
            rowSelection={{
              type:'radio',
              selectedRowKeys: selectedBundle ? [selectedBundle] : [],
              onChange: keys => setSelBundle(keys[0] as string || null),
            }}
            locale={{ emptyText: 'No bundles yet. Click "Manage Bundles" to create one.' }}/>
        )}
      </div>

      {selectedBundle && (
        <div style={{ ...card, borderColor:'rgba(0,212,170,0.2)', background:'rgba(0,212,170,0.03)' }}>
          <div style={{ display:'flex', gap:12, alignItems:'center', flexWrap:'wrap' }}>
            <span style={{ fontSize:13, color:'var(--slate-300)' }}>
              Bundle: <strong style={{ color:'#00d4aa' }}>{bundles.find(b=>b.id===selectedBundle)?.bundle_name}</strong>
              ({bundles.find(b=>b.id===selectedBundle)?.rule_count || 0} rules) → {selProd}
            </span>
            <div style={{ display:'flex', gap:20, fontSize:13, color:'var(--slate-400)', marginLeft:'auto' }}>
              <label style={{ display:'flex', alignItems:'center', gap:8, cursor:'pointer' }}>
                <input type="checkbox" checked={enabled} onChange={e => setEnabled(e.target.checked)}/>Enable rules
              </label>
              <label style={{ display:'flex', alignItems:'center', gap:8, cursor:'pointer' }}>
                <input type="checkbox" checked={replace} onChange={e => setReplace(e.target.checked)}/>Replace existing
              </label>
            </div>
            <Button type="primary" icon={<LinkOutlined/>} loading={assigning} onClick={assignBundle}>
              Assign Bundle
            </Button>
          </div>
        </div>
      )}

      <BundleManagerModal open={modalOpen} onClose={() => setModalOpen(false)} onSaved={loadBundles}/>
    </div>
  )
}


// ── AssignToProductTab — wrapper with product selector + sub-tabs ──────────────
function AssignToProductTab() {
  const [products, setProducts] = useState<any[]>([])
  const [selProd, setSelProd]   = useState('')
  const [assigned, setAssigned] = useState<any[]>([])
  const [loading, setLoading]   = useState(false)

  useEffect(() => {
    api.get('/products').then(r => {
      const list = Array.isArray(r.data) ? r.data : []
      setProducts(list)
      if (list.length > 0) setSelProd(list[0].product_code)
    }).catch(() => {})
  }, [])

  return (
    <div>
      <div style={{ fontSize:13, color:'#6b7280', marginBottom:16 }}>
        Select a product and assign rules — individually from the library or via a reusable bundle.
        Assigned rules appear in Product Config → Rules & Overrides.
      </div>

      <div style={card}>
        <div style={secTitle}>Select Product</div>
        <div style={{ display:'flex', gap:10 }}>
          <Select value={selProd} onChange={v => { setSelProd(v); setAssigned([]) }} style={{ flex:1 }} showSearch>
            {products.map(p => <Option key={p.product_code} value={p.product_code}>
              {p.product_code} — {p.product_name}
            </Option>)}
          </Select>
          <Button icon={<ReloadOutlined/>} loading={loading} onClick={() => { if(selProd) setLoading(true); /* rules tab handles reload */ }}/>
        </div>
      </div>

      <Tabs size="small" defaultActiveKey="rules" items={[
        { key:'rules', label:'📋 Rules',
          children: <RulesSubTab products={products} selProd={selProd} setSelProd={setSelProd}
            assigned={assigned} setAssigned={setAssigned} loading={loading} setLoading={setLoading}/> },
        { key:'bundles', label:'📦 Bundles',
          children: <BundlesSubTab products={products} selProd={selProd}/> },
      ]}/>
    </div>
  )
}



// ══════════════════════════════════════════════════════════════════════════════
// TAB 5 — Manage Fields
// ══════════════════════════════════════════════════════════════════════════════
function ManageFieldsTab({ customFields, onRefresh }: { customFields: CustomField[]; onRefresh: () => void }) {
  const [fname, setFname]   = useState('')
  const [label, setLabel]   = useState('')
  const [dtype, setDtype]   = useState('numeric')
  const [fdesc, setFdesc]   = useState('')
  const [saving, setSaving] = useState(false)

  const allDisplay = [
    ...DEFAULT_FIELDS.map(f => ({ field: f, source: '🔒 Built-in', type: '—', description: '—' })),
    ...customFields.map(f => ({ field: f.field_name, source: '✏️ Custom', type: f.data_type||'—', description: f.description||'—' })),
  ]

  const add = async () => {
    const clean = fname.trim().toLowerCase().replace(/\s+/g,'_')
    if (!clean) { message.error('Field name is required'); return }
    if (DEFAULT_FIELDS.includes(clean)) { message.error(`${clean} is already a built-in field`); return }
    if (!/^[a-z0-9_]+$/.test(clean)) { message.error('Field name can only contain letters, numbers and underscores'); return }
    setSaving(true)
    try {
      await api.post('/rules/custom-fields', { field_name: clean, label: label.trim()||clean, data_type: dtype, description: fdesc.trim() })
      message.success(`Field ${clean} added`); setFname(''); setLabel(''); setFdesc(''); onRefresh()
    } catch(e:any) { message.error(e?.response?.data?.detail || 'Failed to add field') }
    finally { setSaving(false) }
  }

  const remove = async (fieldName: string) => {
    try {
      await api.delete(`/rules/custom-fields/${fieldName}`)
      message.success(`Field ${fieldName} removed`); onRefresh()
    } catch(e:any) { message.error(e?.response?.data?.detail || 'Failed') }
  }

  const cols = [
    { title:Titled('Field','field'), dataIndex:'field', render:(v:string) => <span style={{ fontFamily:'var(--font-mono,monospace)', color:'#00d4aa' }}>{v}</span> },
    { title:Titled('Source','source'), dataIndex:'source', width:110 },
    { title:Titled('Type','type'),   dataIndex:'type',   width:100 },
    { title:Titled('Description','description'), dataIndex:'description' },
    { title:'', width:60, render:(_:any, r:any) => r.source === '✏️ Custom' ? (
      <Popconfirm title={`Remove field ${r.field}?`} onConfirm={() => remove(r.field)} okText="Remove" cancelText="No">
        <Button size="small" danger icon={<DeleteOutlined/>}/>
      </Popconfirm>
    ) : null },
  ]

  return (
    <div>
      <div style={{ fontSize:13, color:'#6b7280', marginBottom:16 }}>
        Add custom fields to the rule condition builder. New fields appear immediately in the Field dropdown when creating rules.
      </div>

      <div style={card}>
        <div style={secTitle}>
          {DEFAULT_FIELDS.length} built-in · {customFields.length} custom · {DEFAULT_FIELDS.length + customFields.length} total
        </div>
        <Table dataSource={allDisplay} columns={cols} rowKey="field" size="small"
          pagination={{ pageSize:15, showSizeChanger:false }}/>
      </div>

      <div style={card}>
        <div style={secTitle}>Add Custom Field</div>
        <div style={{ fontSize:12, color:'#6b7280', marginBottom:12 }}>
          The field name must exactly match the JSON key your underwriting engine sends — e.g. if the engine payload has <code style={{ fontFamily:'var(--font-mono,monospace)', color:'#00d4aa' }}>"creatinine": 1.2</code>, the field name is <code style={{ fontFamily:'var(--font-mono,monospace)', color:'#00d4aa' }}>creatinine</code>.
        </div>
        <div style={{ display:'grid', gridTemplateColumns:'1fr 1fr', gap:12, marginBottom:12 }}>
          <div>
            <div style={{ fontSize:12, color:'#6b7280', marginBottom:4 }}>Field Name *</div>
            <Input value={fname} onChange={e => setFname(e.target.value)} placeholder="e.g. creatinine"
              style={{ fontFamily:'var(--font-mono,monospace)' }}/>
          </div>
          <div>
            <div style={{ fontSize:12, color:'#6b7280', marginBottom:4 }}>Display Label</div>
            <Input value={label} onChange={e => setLabel(e.target.value)} placeholder="e.g. Creatinine Level"/>
          </div>
          <div>
            <div style={{ fontSize:12, color:'#6b7280', marginBottom:4 }}>Data Type</div>
            <Select value={dtype} onChange={setDtype} style={{ width:'100%' }}>
              <Option value="numeric">numeric — numbers (age, BMI, creatinine)</Option>
              <Option value="text">text — string values (state, occupation)</Option>
              <Option value="boolean">boolean — true/false flags</Option>
              <Option value="enum">enum — fixed set of values (gender, diabetes_type)</Option>
            </Select>
          </div>
          <div>
            <div style={{ fontSize:12, color:'#6b7280', marginBottom:4 }}>Description (optional)</div>
            <Input value={fdesc} onChange={e => setFdesc(e.target.value)} placeholder="e.g. Serum creatinine in mg/dL"/>
          </div>
        </div>
        <Button type="primary" icon={<PlusOutlined/>} loading={saving} onClick={add}>
          Add Field
        </Button>
      </div>

      {customFields.length > 0 && (
        <div style={{ ...card, borderColor:'rgba(251,191,36,0.2)', background:'rgba(251,191,36,0.04)' }}>
          <div style={{ fontSize:12, color:'#fbbf24' }}>
            ⚠ Removing a field does not update existing rules that use it. Those rules will continue to reference the old field name — edit or delete them manually in the Custom Rules tab.
          </div>
        </div>
      )}
    </div>
  )
}

// ══════════════════════════════════════════════════════════════════════════════
export default function RuleConfigPage() {
  const [customRules, setRules]   = useState<CustomRule[]>([])
  const [customFields, setFields] = useState<CustomField[]>([])
  const [loading, setLoading]     = useState(false)
  const [activeTab, setTab]       = useState('library')

  const loadRules = async () => {
    setLoading(true)
    try { const r = await api.get('/custom-rules'); setRules(Array.isArray(r.data) ? r.data : []) }
    catch { setRules([]) }
    finally { setLoading(false) }
  }

  const loadFields = async () => {
    try { const r = await api.get('/rules/custom-fields'); setFields(Array.isArray(r.data) ? r.data : []) }
    catch { setFields([]) }
  }

  useEffect(() => { loadRules(); loadFields() }, [])

  const tabs = [
    {
      key: 'library',
      label: <span><BookOutlined/> Rule Library</span>,
      children: <RuleLibraryTab/>,
    },
    {
      key: 'custom',
      label: <span><ThunderboltOutlined/> Custom Rules</span>,
      children: <CustomRulesTab rules={customRules} loading={loading} onRefresh={loadRules}/>,
    },
    {
      key: 'create',
      label: <span><PlusOutlined/> Create Rule</span>,
      children: <CreateRuleTab customFields={customFields} onCreated={() => { loadRules(); setTab('custom') }}/>,
    },
    {
      key: 'assign',
      label: <span><LinkOutlined/> Assign to Product</span>,
      children: <AssignToProductTab/>,
    },
    {
      key: 'fields',
      label: <span><SettingOutlined/> Manage Fields</span>,
      children: <ManageFieldsTab customFields={customFields} onRefresh={loadFields}/>,
    },
  ]

  return (
    <div style={{ padding:'32px 36px' }}>
      <div style={{ marginBottom:24 }}>
        <h1 style={{ fontWeight:700, fontSize:20, color:'var(--slate-200)', margin:0, letterSpacing:'-0.02em', display:'flex', alignItems:'center', gap:10 }}>
          <SettingOutlined style={{ color:'#00d4aa' }}/>Rule Builder
        </h1>
        <p style={{ color:'#6b7280', fontSize:13, marginTop:4, marginBottom:0 }}>
          View the built-in medical impairment library and create custom JSON-based underwriting rules.
        </p>
      </div>
      <Tabs activeKey={activeTab} onChange={setTab} items={tabs}
        tabBarStyle={{ borderBottom:'1px solid var(--alpha-07)', marginBottom:24 }}/>
    </div>
  )
}
