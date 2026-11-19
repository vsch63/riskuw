import { useEffect, useState } from 'react'
import { Form, Input, Upload, Button, Alert, ColorPicker, message, Spin } from 'antd'
import { PlusOutlined, CheckOutlined } from '@ant-design/icons'
import { api } from '../api/client'

interface Branding {
  primary_color?: string
  secondary_color?: string
  logo_url?: string
  company_name?: string
  favicon_url?: string
  support_email?: string
  updated_at?: string
  updated_by?: string
}

function applyBranding(branding: Branding) {
  const root = document.documentElement
  if (branding.primary_color) root.style.setProperty('--brand-primary', branding.primary_color)
  if (branding.secondary_color) root.style.setProperty('--brand-secondary', branding.secondary_color)
  if (branding.logo_url) root.style.setProperty('--brand-logo', `url(${branding.logo_url})`)
  if (branding.company_name) root.style.setProperty('--brand-name', `"${branding.company_name}"`)
  if (branding.favicon_url) {
    const favicon = document.querySelector('link[rel="icon"]') as HTMLLinkElement
    if (favicon) favicon.href = branding.favicon_url
  }
}

export function TenantBrandingForm() {
  const [form] = Form.useForm()
  const [branding, setBranding] = useState<Branding>({})
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [previewUrl, setPreviewUrl] = useState<string>('')

  const load = async () => {
    setLoading(true)
    try {
      const r = await api.get('/tenant/branding')
      if (r.data) {
        setBranding(r.data)
        form.setFieldsValue(r.data)
      }
    } catch {
      message.error('Failed to load branding')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => { load() }, [])

  const onFinish = async (values: Branding) => {
    setSaving(true)
    try {
      await api.put('/tenant/branding', values)
      message.success('Branding saved')
      load()
    } catch (e: any) {
      message.error(e?.response?.data?.detail || 'Failed to save')
    } finally {
      setSaving(false)
    }
  }

  const handleLogoChange = async (info: any) => {
    if (info.file.status === 'done') {
      const url = URL.createObjectURL(info.file.originFileObj!)
      setPreviewUrl(url)
      form.setFieldValue('logo_url', url)
    }
  }

  if (loading) return <Spin size="large" style={{ display: 'block', margin: '60px auto' }} />

  return (
    <div style={{ maxWidth: 900 }}>
      <Alert
        message="Customize your tenant's visual identity. Changes apply globally to all users in this tenant."
        type="info" showIcon
        style={{ marginBottom: 24, background: 'rgba(0,212,170,0.05)', border: '1px solid rgba(0,212,170,0.18)' }}
      />

      <Form form={form} layout="vertical" onFinish={onFinish} requiredMark={false}>
        <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 24, marginBottom: 24 }}>
          {/* Colors */}
          <div style={{ background: 'var(--alpha-02)', border: '1px solid var(--alpha-07)', borderRadius: 12, padding: '20px 24px' }}>
            <div style={{ fontSize: 11, fontWeight: 600, color: '#6b7280', textTransform: 'uppercase', letterSpacing: '0.08em', marginBottom: 16 }}>
              Colors
            </div>
            <Form.Item name="primary_color" label="Primary Color" help="Main brand color (buttons, links, accents)">
              <ColorPicker
                format="hex"
                style={{ width: '100%' }}
                value={branding.primary_color || '#00d4aa'}
                onChange={color => form.setFieldValue('primary_color', color?.hex || '#00d4aa')}
              />
            </Form.Item>
            <Form.Item name="secondary_color" label="Secondary Color" help="Supporting brand color">
              <ColorPicker
                format="hex"
                style={{ width: '100%' }}
                value={branding.secondary_color || '#0f172a'}
                onChange={color => form.setFieldValue('secondary_color', color?.hex || '#0f172a')}
              />
            </Form.Item>
          </div>

          {/* Company & Logo */}
          <div style={{ background: 'var(--alpha-02)', border: '1px solid var(--alpha-07)', borderRadius: 12, padding: '20px 24px' }}>
            <div style={{ fontSize: 11, fontWeight: 600, color: '#6b7280', textTransform: 'uppercase', letterSpacing: '0.08em', marginBottom: 16 }}>
              Identity
            </div>
            <Form.Item name="company_name" label="Company Name" help="Displayed in header, emails, and documents">
              <Input placeholder="Acme Insurance Ltd" />
            </Form.Item>
            <Form.Item name="support_email" label="Support Email" help="Contact email shown in help footers">
              <Input placeholder="support@acme.com" />
            </Form.Item>
            <Form.Item name="logo_url" label="Logo" help="PNG/SVG, max 200px width. Recommended: transparent background">
              <Upload
                accept="image/png,image/svg+xml,image/jpeg"
                listType="picture-card"
                onChange={handleLogoChange}
                showUploadList={false}
              >
                {previewUrl || branding.logo_url ? (
                  <img src={previewUrl || branding.logo_url} alt="Logo preview" style={{ width: 120, height: 80, objectFit: 'contain' }} />
                ) : (
                  <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center', height: 80 }}>
                    <PlusOutlined style={{ fontSize: 24, color: 'var(--slate-500)' }} />
                    <span style={{ fontSize: 12, color: 'var(--slate-500)', marginTop: 8 }}>Upload Logo</span>
                  </div>
                )}
              </Upload>
            </Form.Item>
            <Form.Item name="favicon_url" label="Favicon URL" help="Optional .ico or .png URL (32x32)">
              <Input placeholder="https://cdn.example.com/favicon.ico" />
            </Form.Item>
          </div>
        </div>

        {/* Live Preview */}
        <div style={{ background: 'var(--alpha-02)', border: '1px solid var(--alpha-07)', borderRadius: 12, padding: '20px 24px', marginBottom: 24 }}>
          <div style={{ fontSize: 11, fontWeight: 600, color: '#6b7280', textTransform: 'uppercase', letterSpacing: '0.08em', marginBottom: 16 }}>
            Live Preview
          </div>
          <div style={{
            padding: '24px', borderRadius: 8,
            background: 'var(--navy-800)', border: '1px solid var(--alpha-06)',
            display: 'flex', alignItems: 'center', gap: 16
          }}>
            {(previewUrl || branding.logo_url) && (
              <img src={previewUrl || branding.logo_url} alt="Logo" style={{ height: 40, maxWidth: 160 }} />
            )}
            <div style={{ flex: 1 }}>
              <div style={{ fontSize: 18, fontWeight: 700, color: branding.primary_color || '#00d4aa' }}>
                {branding.company_name || 'Your Company Name'}
              </div>
              <div style={{ fontSize: 12, color: 'var(--slate-400)', marginTop: 4 }}>
                Primary: {branding.primary_color || '#00d4aa'} • Secondary: {branding.secondary_color || '#0f172a'}
              </div>
            </div>
            <Button type="primary" style={{ background: branding.primary_color || '#00d4aa', borderColor: branding.primary_color || '#00d4aa', color: '#060d1f' }}>
              Primary Button
            </Button>
          </div>
        </div>

        <Button type="primary" htmlType="submit" loading={saving} icon={<CheckOutlined />} size="large">
          Save Branding
        </Button>
      </Form>
    </div>
  )
}