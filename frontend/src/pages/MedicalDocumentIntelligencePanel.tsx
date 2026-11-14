import { useEffect, useMemo, useState } from 'react'
import { Alert, Button, Card, Input, Spin, Tag, Upload, message } from 'antd'
import { CheckCircleOutlined, FileTextOutlined, UploadOutlined } from '@ant-design/icons'
import { api, apiErrorMessage } from '../api/client'

const { Dragger } = Upload

type AnyRecord = Record<string, any>

interface Props {
  applicantId?: string
  onVerified: (fields: AnyRecord, metadata?: { document_id?: string; extraction_id?: string }) => void
}

function valueAt(root: AnyRecord, path: string): any {
  return path.split('.').reduce((current, key) => current?.[key], root)
}

function setValue(root: AnyRecord, path: string, value: any) {
  const keys = path.split('.')
  let current = root
  keys.forEach((key, index) => {
    if (index === keys.length - 1) current[key] = value
    else current = current[key] || (current[key] = {})
  })
}

function numeric(value: any): number | undefined {
  if (value === undefined || value === null || value === '') return undefined
  const parsed = Number(value)
  return Number.isFinite(parsed) ? parsed : undefined
}

function toFormFields(extraction: AnyRecord): AnyRecord {
  const fields: AnyRecord = {}
  const measurements = extraction.measurements || {}
  const systolic = numeric(measurements.systolic_bp?.value)
  const diastolic = numeric(measurements.diastolic_bp?.value)
  const height = numeric(measurements.height?.value)
  const weight = numeric(measurements.weight?.value)
  const bmi = numeric(measurements.bmi?.value)
  if (systolic !== undefined) fields.systolic_bp = systolic
  if (diastolic !== undefined) fields.diastolic_bp = diastolic
  if (height !== undefined) fields.height_inches = measurements.height?.unit?.toLowerCase() === 'cm' ? height / 2.54 : height
  if (weight !== undefined) fields.weight_lbs = measurements.weight?.unit?.toLowerCase() === 'kg' ? weight * 2.2046226 : weight
  if (bmi !== undefined) fields.bmi = bmi
  const diabetes = String(extraction.diabetes?.diabetes_type || '').toUpperCase().replace(/\s/g, '')
  if (diabetes.includes('TYPE1')) fields.diabetes_type = 'TYPE1'
  if (diabetes.includes('TYPE2')) fields.diabetes_type = 'TYPE2'
  const conditions = (extraction.medical_conditions || []).map((item: AnyRecord) => String(item.condition || '').toLowerCase())
  if (conditions.some((item: string) => item.includes('hypertension') || item.includes('high blood pressure'))) fields.heart_condition = 'HYPERTENSION'
  const boolMap: Record<string, string> = {
    hiv: 'hiv_positive', cirrhosis: 'cirrhosis', stroke: 'stroke_history',
    kidney: 'kidney_disease', renal: 'kidney_disease', depression: 'depression_history',
    epilepsy: 'epilepsy', copd: 'copd',
  }
  Object.entries(boolMap).forEach(([needle, field]) => {
    if (conditions.some((item: string) => item.includes(needle))) fields[field] = true
  })
  return fields
}

export default function MedicalDocumentIntelligencePanel({ applicantId = 'APP-001', onVerified }: Props) {
  const [documentId, setDocumentId] = useState<string>()
  const [extractionId, setExtractionId] = useState<string>()
  const [extraction, setExtraction] = useState<AnyRecord>()
  const [file, setFile] = useState<File>()
  const [previewUrl, setPreviewUrl] = useState<string>()
  const [editing, setEditing] = useState<Record<string, string>>({})
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [verified, setVerified] = useState(false)
  const [profileApplied, setProfileApplied] = useState(false)

  useEffect(() => () => { if (previewUrl) URL.revokeObjectURL(previewUrl) }, [previewUrl])

  const editablePaths = useMemo(() => {
    if (!extraction) return [] as string[]
    const paths: string[] = []
    Object.keys(extraction.measurements || {}).forEach(key => {
      if (extraction.measurements?.[key]) paths.push(`measurements.${key}.value`)
    })
    ;(extraction.medical_conditions || []).forEach((_item: AnyRecord, index: number) => paths.push(`medical_conditions.${index}.condition`))
    return paths
  }, [extraction])

  const displayValue = (path: string) => editing[path] !== undefined ? editing[path] : String(valueAt(extraction || {}, path) ?? '')

  const uploadAndExtract = async (selected: File) => {
    setBusy(true); setError(''); setExtraction(undefined); setVerified(false); setProfileApplied(false)
    setFile(selected)
    if (previewUrl) URL.revokeObjectURL(previewUrl)
    setPreviewUrl(URL.createObjectURL(selected))
    try {
      const form = new FormData()
      form.append('applicant_id', applicantId)
      form.append('document_type', 'medical_report')
      form.append('file', selected)
      const uploaded = await api.post('/v1/medical-documents/upload', form, { headers: { 'Content-Type': 'multipart/form-data' } })
      const id = uploaded.data.document_id as string
      setDocumentId(id)
      const extracted = await api.post(`/v1/medical-documents/${encodeURIComponent(id)}/extract`, undefined, { timeout: 120_000 })
      setExtractionId(extracted.data.extraction_id)
      setExtraction(extracted.data.extraction)
      const initial: Record<string, string> = {}
      const extractedPaths: string[] = []
      Object.keys(extracted.data.extraction.measurements || {}).forEach(key => {
        if (extracted.data.extraction.measurements?.[key]) extractedPaths.push(`measurements.${key}.value`)
      })
      ;(extracted.data.extraction.medical_conditions || []).forEach((_item: AnyRecord, index: number) => extractedPaths.push(`medical_conditions.${index}.condition`))
      extractedPaths.forEach(path => { initial[path] = String(valueAt(extracted.data.extraction, path) ?? '') })
      setEditing(initial)
    } catch (e) {
      setError(apiErrorMessage(e, 'Medical document extraction failed'))
    } finally { setBusy(false) }
  }

  const verify = async (accept: boolean) => {
    if (!documentId || !extraction) return
    setBusy(true); setError('')
    try {
      const corrections = accept ? Object.entries(editing)
        .filter(([path, value]) => value !== String(valueAt(extraction, path) ?? ''))
        .map(([path, value]) => ({ path, action: 'edit', value })) : []
      await api.post(`/v1/medical-documents/${encodeURIComponent(documentId)}/verify`, {
        verified: accept, corrections, notes: accept ? 'Reviewed in Medical Document Intelligence panel' : 'Rejected by reviewer',
      })
      if (accept) {
        const corrected = JSON.parse(JSON.stringify(extraction))
        corrections.forEach(({ path, value }) => setValue(corrected, path, value))
        let savedProfile = false
        try {
          await api.post(`/v1/applicants/${encodeURIComponent(applicantId)}/medical-profile`, { document_id: documentId })
          savedProfile = true
        } catch {
          // An intake applicant may not yet exist in applicant_master. The
          // verified extraction still applies to the current form and can be
          // applied after the authoritative applicant record is created.
        }
        setExtraction(corrected); setVerified(true); setProfileApplied(savedProfile)
        onVerified(toFormFields(corrected), { document_id: documentId, extraction_id: extractionId })
        message.success(savedProfile
          ? 'Medical extraction verified and applicant profile updated'
          : 'Medical extraction verified; fields applied to the form for review')
      } else {
        message.warning('Medical extraction rejected; it was not applied to underwriting')
      }
    } catch (e) { setError(apiErrorMessage(e, 'Could not record medical review')) }
    finally { setBusy(false) }
  }

  const source = (item: AnyRecord) => item?.source_text ? `${item.source_page ? `p.${item.source_page} · ` : ''}${item.source_text}` : 'Source not stated'

  return <Card
    title={<span><FileTextOutlined /> Medical Document Intelligence</span>}
    style={{ marginBottom: 24 }}
    extra={<Tag color="gold">Synthetic / review required</Tag>}
  >
    {!extraction && !busy && <Dragger
      accept=".pdf,.jpg,.jpeg,.png,.tiff"
      maxCount={1}
      showUploadList={false}
      beforeUpload={(selected) => { void uploadAndExtract(selected); return false }}
    >
      <p className="ant-upload-drag-icon"><UploadOutlined /></p>
      <p>Upload one synthetic medical report, laboratory report, or prescription</p>
      <p className="ant-upload-hint">PDF, JPG, PNG, or TIFF · maximum 10 MB</p>
    </Dragger>}
    {busy && <div style={{ padding: 24, textAlign: 'center' }}><Spin /> <span style={{ marginLeft: 10 }}>Processing document…</span></div>}
    {error && <Alert type="error" showIcon message={error} style={{ marginTop: 12 }} />}
    {extraction && !busy && <>
      <Alert type="warning" showIcon message="AI extraction is factual assistance only. Verify every value against the source before applying it." style={{ marginBottom: 12 }} />
      <div style={{ display: 'grid', gridTemplateColumns: 'minmax(280px, 1fr) minmax(320px, 1.2fr)', gap: 16 }}>
        <div style={{ minHeight: 360, border: '1px solid #334155', borderRadius: 8, overflow: 'hidden', background: '#0f172a' }}>
          {file?.type.startsWith('image/') ? <img src={previewUrl} alt="Uploaded medical document" style={{ width: '100%', maxHeight: 600, objectFit: 'contain' }} /> :
            <iframe title="Original medical document" src={previewUrl} style={{ border: 0, width: '100%', height: 600 }} />}
        </div>
        <div>
          <strong>Extracted findings</strong>
          {editablePaths.map(path => <div key={path} style={{ marginTop: 10 }}>
            <div style={{ fontSize: 12, color: '#64748b' }}>{path}</div>
            <Input value={displayValue(path)} disabled={verified} onChange={e => setEditing(current => ({ ...current, [path]: e.target.value }))} />
            <div style={{ fontSize: 11, color: '#64748b', marginTop: 3 }}>
              {path.startsWith('medical_conditions.') ? source(extraction.medical_conditions[Number(path.split('.')[1])] || {}) : source(valueAt(extraction, path.replace(/\.value$/, '')) || {})}
            </div>
          </div>)}
          {(extraction.medications || []).map((item: AnyRecord, index: number) => <div key={`med-${index}`} style={{ marginTop: 12 }}>
            <Tag color="blue">Medication</Tag> {item.name} {item.dosage || ''} {item.frequency || ''}
            <div style={{ fontSize: 11, color: '#64748b' }}>{source(item)}</div>
          </div>)}
          {(extraction.laboratory_findings || []).map((item: AnyRecord, index: number) => <div key={`lab-${index}`} style={{ marginTop: 12 }}>
            <Tag color="purple">Laboratory</Tag> {item.test}: {item.value ?? 'not stated'} {item.unit || ''}
            <div style={{ fontSize: 11, color: '#64748b' }}>{source(item)}</div>
          </div>)}
          <div style={{ marginTop: 16, display: 'flex', gap: 8 }}>
            {!verified && <>
              <Button type="primary" icon={<CheckCircleOutlined />} loading={busy} onClick={() => void verify(true)}>Verify &amp; apply</Button>
              <Button danger loading={busy} onClick={() => void verify(false)}>Reject</Button>
            </>}
            {verified && <Tag color="green">Verified · {profileApplied ? 'profile updated' : 'form updated'}</Tag>}
          </div>
        </div>
      </div>
    </>}
  </Card>
}
