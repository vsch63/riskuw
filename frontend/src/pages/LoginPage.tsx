import { useState, useRef, useEffect } from 'react'
import { Form, Input, Button, Alert, message, Space, QRCode, Spin } from 'antd'
import {
  UserOutlined, LockOutlined, SafetyOutlined, ArrowRightOutlined,
  ArrowLeftOutlined, MailOutlined, CheckCircleOutlined,
} from '@ant-design/icons'
import { authAPI, ssoAPI, apiErrorMessage } from '../api/client'
import { useAuthStore } from '../context/authStore'
import type { AuthUser } from '../types'

/* ─── tiny shield SVG ─────────────────────────────────────────── */
const ShieldIcon = () => (
  <svg width="36" height="36" viewBox="0 0 36 36" fill="none">
    <path
      d="M18 3 L32 8 L32 20 C32 27 18 33 18 33 C18 33 4 27 4 20 L4 8 Z"
      fill="none" stroke="#00d4aa" strokeWidth="1.8" strokeLinejoin="round"
    />
    <path
      d="M12 18 L16 22 L24 14"
      stroke="#00d4aa" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"
    />
  </svg>
)

/* ─── 6-digit OTP input ────────────────────────────────────────── */
function OTPInput({ onComplete }: { onComplete: (code: string) => void }) {
  const [digits, setDigits] = useState<string[]>(Array(6).fill(''))
  const refs = useRef<(HTMLInputElement | null)[]>([])

  const handleKey = (i: number, e: React.KeyboardEvent<HTMLInputElement>) => {
    if (e.key === 'Backspace') {
      if (digits[i]) {
        const next = [...digits]; next[i] = ''
        setDigits(next)
      } else if (i > 0) {
        refs.current[i - 1]?.focus()
      }
    }
  }

  const handleChange = (i: number, val: string) => {
    const ch = val.replace(/\D/g, '').slice(-1)
    const next = [...digits]; next[i] = ch
    setDigits(next)
    if (ch && i < 5) refs.current[i + 1]?.focus()
    if (next.every(Boolean)) onComplete(next.join(''))
  }

  const handlePaste = (e: React.ClipboardEvent) => {
    const pasted = e.clipboardData.getData('text').replace(/\D/g, '').slice(0, 6)
    if (pasted.length === 6) {
      setDigits(pasted.split(''))
      onComplete(pasted)
    }
  }

  return (
    <div style={{ display: 'flex', gap: 10, justifyContent: 'center', margin: '28px 0' }}>
      {digits.map((d, i) => (
        <input
          key={i}
          ref={(el) => { refs.current[i] = el }}
          value={d}
          maxLength={1}
          inputMode="numeric"
          onKeyDown={(e) => handleKey(i, e)}
          onChange={(e) => handleChange(i, e.target.value)}
          onPaste={handlePaste}
          style={{
            width: 48, height: 56,
            background: 'var(--alpha-06)',
            border: `2px solid ${d ? '#00d4aa' : 'var(--alpha-14)'}`,
            borderRadius: 10,
            color: 'var(--white)',
            fontSize: 24,
            fontFamily: "'JetBrains Mono', monospace",
            fontWeight: 600,
            textAlign: 'center',
            outline: 'none',
            transition: 'border-color 180ms',
            cursor: 'text',
          }}
          onFocus={(e) => (e.target.style.borderColor = '#00d4aa')}
          onBlur={(e) => (e.target.style.borderColor = d ? '#00d4aa' : 'var(--alpha-14)')}
        />
      ))}
    </div>
  )
}

/* ─── Animated background grid ────────────────────────────────── */
const GridBg = () => (
  <svg
    style={{ position: 'absolute', inset: 0, width: '100%', height: '100%', opacity: 0.07 }}
    xmlns="http://www.w3.org/2000/svg"
  >
    <defs>
      <pattern id="grid" width="40" height="40" patternUnits="userSpaceOnUse">
        <path d="M 40 0 L 0 0 0 40" fill="none" stroke="#00d4aa" strokeWidth="0.6" />
      </pattern>
    </defs>
    <rect width="100%" height="100%" fill="url(#grid)" />
  </svg>
)

/* Capabilities, not unverified performance or accuracy claims. */
const STATS = [
  { label: 'Underwriting decisions', value: 'Rules-based' },
  { label: 'Referred cases', value: 'Human review' },
  { label: 'Pilot evaluation', value: 'Shadow mode' },
  { label: 'Performance targets', value: 'Pilot-defined' },
]

type Step = 'credentials' | 'mfa' | 'forgot' | 'reset_mfa' | 'reset_password' | 'reset_done' | 'change_password' | 'change_done'

/* ═══════════════════════════════════════════════════════════════ */
export default function LoginPage() {
  const [step, setStep] = useState<Step>('credentials')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [otpLoading, setOtpLoading] = useState(false)
  const [resetToken, setResetToken] = useState('')
  const [resetMfaRequired, setResetMfaRequired] = useState(false)
  const [forgotSent, setForgotSent] = useState(false)
  const { setUser, setMFAPending, mfaUsername, mfaSessionToken, clearMFA } = useAuthStore()
  const [form] = Form.useForm()
  const [forgotForm] = Form.useForm()
  const [resetForm] = Form.useForm()
  const [changePasswordForm] = Form.useForm()

  // MFA enrollment state
  const [enrollRequired, setEnrollRequired] = useState(false)
  const [mfaSecret, setMfaSecret] = useState('')
  const [mfaOtpUri, setMfaOtpUri] = useState('')
  const [enrollPhase, setEnrollPhase] = useState<'setup' | 'verify'>('setup')
  const [enrollLoading, setEnrollLoading] = useState(false)
  const enrollmentAttempt = useRef(0)

  // SSO provider buttons (from /auth/sso/providers — active providers only)
  const [ssoProviders, setSsoProviders] = useState<{ provider_code: string; display_name: string }[]>([])
  const [ssoLoading, setSsoLoading] = useState(false)

  useEffect(() => { setError('') }, [step])

  // Auto-redirect after forced password change (user is already logged in)
  useEffect(() => {
    if (step === 'change_done') {
      const timer = setTimeout(() => {
        window.location.href = '/'
      }, 1500)
      return () => clearTimeout(timer)
    }
  }, [step])

  // Load active SSO providers for the login card
  useEffect(() => {
    let cancelled = false
    ssoAPI.providers()
      .then((res) => { if (!cancelled) setSsoProviders(res.data ?? []) })
      .catch(() => { /* no providers configured / unreachable — hide the section */ })
    return () => { cancelled = true }
  }, [])

  const handleSso = async (providerCode: string) => {
    setSsoLoading(true); setError('')
    try {
      const res = await ssoAPI.authorize(providerCode)
      window.location.href = res.data.authorize_url
      // no return — the browser navigates to the IdP
    } catch {
      setSsoLoading(false)
      setError('Could not start SSO sign-in. Please try again or use your password.')
    }
  }

  /* Fetch once per attempt; mounting effects can run twice in StrictMode and
     would otherwise replace the pending secret after the first QR is shown. */
  const initializeEnrollment = async (username: string, sessionToken: string) => {
    const attempt = ++enrollmentAttempt.current
    setEnrollLoading(true); setError('')
    setMfaSecret(''); setMfaOtpUri(''); setEnrollPhase('setup')
    try {
      const { data } = await authAPI.setupMFA(username, sessionToken)
      if (attempt !== enrollmentAttempt.current) return
      if (!data.secret || !data.otpauth_uri) throw new Error('Authenticator setup is unavailable. Please sign in again.')
      setMfaSecret(data.secret)
      setMfaOtpUri(data.otpauth_uri)
    } catch (error: unknown) {
      if (attempt === enrollmentAttempt.current) {
        setError(apiErrorMessage(error, 'Could not prepare authenticator setup. Please retry or sign in again.'))
      }
    } finally {
      if (attempt === enrollmentAttempt.current) setEnrollLoading(false)
    }
  }

  const returnToLogin = () => {
    enrollmentAttempt.current++
    clearMFA(); setStep('credentials'); setEnrollRequired(false)
    setMfaSecret(''); setMfaOtpUri(''); setEnrollPhase('setup'); setEnrollLoading(false)
    setError('')
  }

  // Read token from URL on mount (for email link clicks)
  useEffect(() => {
    const params = new URLSearchParams(window.location.search)
    const token  = params.get('token')
    const mfa    = params.get('mfa')
    if (token) {
      setResetToken(token)
      setResetMfaRequired(mfa === 'required')
      setStep(mfa === 'required' ? 'reset_mfa' : 'reset_password')
      // Clean URL
      window.history.replaceState({}, '', window.location.pathname)
    }
  }, [])

  /* ── Step 1: username + password ── */
  const handleLogin = async (values: { username: string; password: string }) => {
    setLoading(true); setError('')
    try {
      const res  = await authAPI.login(values.username, values.password)
      const data = res.data
      if (data.mfa_required) {
        const username = data.username ?? values.username
        setMFAPending(username, data.mfa_session_token)
        setEnrollRequired(!!data.mfa_enrollment_required)
        setEnrollPhase('setup')
        setMfaSecret('')
        setMfaOtpUri('')
        setStep('mfa')
        if (data.mfa_enrollment_required) {
          await initializeEnrollment(username, data.mfa_session_token)
        }
        return
      }
      // No MFA required — check if password change is forced
      if (data.password_change_required) {
        const user: AuthUser = {
          username:    data.username ?? values.username,
          role:        data.role ?? 'underwriter',
          full_name:   data.full_name ?? '',
          token:       data.access_token,
          tenant_id:   data.tenant_id ?? '',
          tenant_name: data.tenant_name ?? '',
        }
        setUser(user)
        setStep('change_password')
        return
      }
      const user: AuthUser = {
        username:    data.username ?? values.username,
        role:        data.role ?? 'underwriter',
        full_name:   data.full_name ?? '',
        token:       data.access_token,
        tenant_id:   data.tenant_id ?? '',
        tenant_name: data.tenant_name ?? '',
      }
      setUser(user)
    } catch (e: unknown) {
      setError(apiErrorMessage(e, 'Login failed. Check your credentials.'))
    } finally {
      setLoading(false)
    }
  }

  /* ── Step 2: TOTP verify (login) ── */
  const handleOTP = async (code: string) => {
    setOtpLoading(true); setError('')
    try {
      const res  = await authAPI.verifyMFA(code, mfaUsername, mfaSessionToken)
      const data = res.data
      const user: AuthUser = {
        username:    data.username ?? mfaUsername,
        role:        data.role ?? 'underwriter',
        full_name:   data.full_name ?? '',
        token:       data.access_token,
        tenant_id:   data.tenant_id ?? '',
        tenant_name: data.tenant_name ?? '',
      }
      setUser(user)
      if (data.password_change_required) {
        setStep('change_password')
      } else {
        message.success('Authenticated successfully')
      }
    } catch (error: unknown) {
      setError(apiErrorMessage(error, 'Invalid code. Please try again.'))
    } finally {
      setOtpLoading(false)
    }
  }

  /* ── Step 2b: TOTP enroll (login enforcement) ── */
  const handleEnrollOTP = async (code: string) => {
    setOtpLoading(true); setError('')
    try {
      const res  = await authAPI.verifySetupMFA(mfaUsername, mfaSessionToken, code)
      const data = res.data
      const user: AuthUser = {
        username:    data.username ?? mfaUsername,
        role:        data.role ?? 'underwriter',
        full_name:   data.full_name ?? '',
        token:       data.access_token,
        tenant_id:   data.tenant_id ?? '',
        tenant_name: data.tenant_name ?? '',
      }
      setUser(user)
      if (data.password_change_required) {
        setStep('change_password')
      } else {
        message.success('MFA enabled — you are signed in')
      }
    } catch (error: unknown) {
      setError(apiErrorMessage(error, 'Invalid code. Please try again.'))
    } finally {
      setOtpLoading(false)
    }
  }

  /* ── Forgot password: send email ── */
  const handleForgot = async (values: { identifier: string }) => {
    setLoading(true); setError('')
    try {
      await authAPI.forgotPassword(values.identifier)
      setForgotSent(true)
    } catch {
      // Always show success to avoid user enumeration
      setForgotSent(true)
    } finally {
      setLoading(false)
    }
  }

  /* ── Reset MFA verify (before new password) ── */
  const handleResetMFA = async (code: string) => {
    setOtpLoading(true); setError('')
    try {
      await authAPI.verifyResetMFA(resetToken, code)
      setStep('reset_password')
    } catch (e: unknown) {
      const err = e as { response?: { data?: { detail?: string } } }
      setError(err.response?.data?.detail ?? 'Invalid code. Please try again.')
    } finally {
      setOtpLoading(false)
    }
  }

  /* ── Set new password ── */
  const handleResetPassword = async (values: { new_password: string; confirm_password: string }) => {
    if (values.new_password !== values.confirm_password) {
      setError('Passwords do not match'); return
    }
    setLoading(true); setError('')
    try {
      await authAPI.resetPasswordConfirm(resetToken, values.new_password)
      setStep('reset_done')
    } catch (e: unknown) {
      const err = e as { response?: { data?: { detail?: string } } }
      setError(err.response?.data?.detail ?? 'Reset failed. The link may have expired.')
    } finally {
      setLoading(false)
    }
  }

  /* ── Force password change (after login when must_change_password=true) ── */
  const handleChangePassword = async (values: { new_password: string; confirm_password: string }) => {
    if (values.new_password !== values.confirm_password) {
      setError('Passwords do not match'); return
    }
    setLoading(true); setError('')
    try {
      // Use the user's own username from the auth store
      const { user } = useAuthStore.getState()
      const username = user?.username
      if (!username) throw new Error('No user session')
      // Call the admin reset-password endpoint (actor is self)
      await fetch(`/auth/users/${username}/reset-password`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          'Authorization': `Bearer ${localStorage.getItem('riskuw_token')}`,
        },
        body: JSON.stringify({ new_password: values.new_password, actor_username: username }),
      })
      setStep('change_done')
    } catch (e: unknown) {
      setError('Password change failed. Please try again.')
    } finally {
      setLoading(false)
    }
  }

  /* ── shared back button ── */
  const BackBtn = ({ to, label = 'Back to login' }: { to: Step; label?: string }) => (
    <button
      onClick={() => {
        if (to === 'credentials') returnToLogin()
        else { clearMFA(); setStep(to); setError('') }
        setForgotSent(false)
      }}
      style={{
        background: 'none', border: 'none', color: 'var(--teal-400)',
        cursor: 'pointer', display: 'flex', alignItems: 'center', gap: 6,
        fontSize: 13, marginBottom: 36, padding: 0,
      }}
    >
      <ArrowLeftOutlined /> {label}
    </button>
  )

  /* ── panel content by step ── */
  const renderStep = () => {

    /* ── credentials ── */
    if (step === 'credentials') return (
      <>
        <div style={{ marginBottom: 40 }}>
          <h2 style={{
            fontFamily: 'var(--font-display)', fontWeight: 700,
            fontSize: 28, color: 'var(--white)', letterSpacing: '-0.02em', marginBottom: 8,
          }}>Sign in</h2>
          <p style={{ color: 'var(--slate-400)', fontSize: 14 }}>
            Access your underwriting workspace
          </p>
        </div>

        {error && (
          <Alert message={error} type="error" showIcon
            style={{ marginBottom: 20, background: 'rgba(239,68,68,0.08)', border: '1px solid rgba(239,68,68,0.25)' }} />
        )}

        <Form form={form} onFinish={handleLogin} layout="vertical" requiredMark={false}>
          <Form.Item name="username" label="Username"
            rules={[{ required: true, message: 'Username is required' }]}>
            <Input prefix={<UserOutlined style={{ color: 'var(--slate-500)' }} />}
              placeholder="your.username" size="large" autoComplete="username" />
          </Form.Item>

          <Form.Item name="password" label="Password" style={{ marginTop: 16 }}
            rules={[{ required: true, message: 'Password is required' }]}>
            <Input.Password prefix={<LockOutlined style={{ color: 'var(--slate-500)' }} />}
              placeholder="••••••••" size="large" autoComplete="current-password" />
          </Form.Item>

          {/* Forgot password link */}
          <div style={{ textAlign: 'right', marginTop: -8, marginBottom: 4 }}>
            <button type="button"
              onClick={() => { setStep('forgot'); setError('') }}
              style={{
                background: 'none', border: 'none', color: 'var(--teal-400)',
                cursor: 'pointer', fontSize: 13, padding: 0,
              }}>
              Forgot password?
            </button>
          </div>

          <Button type="primary" htmlType="submit" loading={loading} size="large" block
            style={{ marginTop: 20, height: 48, fontSize: 15, fontWeight: 600 }}
            icon={<ArrowRightOutlined />} iconPosition="end">
            Continue
          </Button>
        </Form>

        {ssoProviders.length > 0 && (
          <div style={{ marginTop: 24 }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 12, marginBottom: 16 }}>
              <div style={{ flex: 1, height: 1, background: 'rgba(148,163,184,0.2)' }} />
              <span style={{ fontSize: 12, color: 'var(--slate-500)', whiteSpace: 'nowrap' }}>
                or sign in with SSO
              </span>
              <div style={{ flex: 1, height: 1, background: 'rgba(148,163,184,0.2)' }} />
            </div>
            <Space direction="vertical" style={{ width: '100%' }} size={12}>
              {ssoProviders.map((p) => (
                <Button key={p.provider_code} size="large" block
                  loading={ssoLoading}
                  icon={<SafetyOutlined />}
                  onClick={() => handleSso(p.provider_code)}
                  style={{ height: 44, fontSize: 14 }}>
                  Continue with {p.display_name}
                </Button>
              ))}
            </Space>
          </div>
        )}

        <div style={{
          marginTop: 32, padding: '14px 16px',
          background: 'rgba(0,212,170,0.05)',
          border: '1px solid rgba(0,212,170,0.15)',
          borderRadius: 8, fontSize: 12, color: 'var(--slate-400)',
        }}>
          <SafetyOutlined style={{ color: 'var(--teal-500)', marginRight: 8 }} />
          All sessions are encrypted · TOTP MFA enforced for privileged roles
        </div>
      </>
    )

    /* ── login MFA ── */
    if (step === 'mfa') return (
      <>
        <BackBtn to="credentials" />
        <div style={{ textAlign: 'center', marginBottom: 8 }}>
          <div style={{
            display: 'inline-flex', alignItems: 'center', justifyContent: 'center',
            width: 64, height: 64,
            background: 'rgba(0,212,170,0.1)', border: '1.5px solid rgba(0,212,170,0.3)',
            borderRadius: '50%', marginBottom: 20,
          }}>
            <SafetyOutlined style={{ fontSize: 26, color: 'var(--teal-400)' }} />
          </div>
          <h2 style={{
            fontFamily: 'var(--font-display)', fontWeight: 700,
            fontSize: 26, color: 'var(--white)', letterSpacing: '-0.02em', marginBottom: 8,
          }}>
            {enrollRequired ? 'Set up authenticator' : 'Two-factor verification'}
          </h2>
          <p style={{ color: 'var(--slate-400)', fontSize: 14, lineHeight: 1.6 }}>
            {enrollRequired
              ? 'Your account has not set up an authenticator yet. Complete this one-time setup to sign in.'
              : 'Enter the 6-digit code from your authenticator app'}
          </p>
          <p style={{ marginTop: 8, fontFamily: 'var(--font-mono)', color: 'var(--teal-500)', fontSize: 13 }}>
            {mfaUsername}
          </p>
        </div>

        {enrollRequired && enrollLoading && (
          <div style={{ textAlign: 'center', margin: '24px 0' }} role="status">
            <Spin /> <span style={{ color: 'var(--slate-400)', marginLeft: 8 }}>Preparing authenticator setup…</span>
          </div>
        )}

        {enrollRequired && mfaSecret && mfaOtpUri && (
          <div style={{ marginBottom: 12, padding: '14px 16px', background: 'rgba(0,212,170,0.05)',
            border: '1px solid rgba(0,212,170,0.15)', borderRadius: 8, fontSize: 13 }}>
            <div style={{ fontWeight: 600, color: 'var(--teal-400)', marginBottom: 4 }}>
              1. Add RiskUW to an authenticator app
            </div>
            <p style={{ color: 'var(--slate-300)', lineHeight: 1.6 }}>
              Install Google Authenticator, Microsoft Authenticator, or Authy on your phone.
              Open the app, choose <strong>Add account</strong>, then <strong>Scan QR code</strong>.
            </p>
            <div style={{ display: 'flex', justifyContent: 'center', margin: '16px 0' }}>
              <QRCode value={mfaOtpUri} size={180} color="#000" bgColor="#fff" />
            </div>
            <p style={{ color: 'var(--slate-300)', lineHeight: 1.6 }}>
              Can't scan? Choose <strong>Enter a setup key</strong>, name the account <strong>RiskUW</strong>,
              and enter this key with <strong>Time-based</strong> selected:
            </p>
            <div style={{ fontFamily: 'var(--font-mono)', color: 'var(--white)', marginBottom: 8,
              fontSize: 14, letterSpacing: '0.05em', overflowWrap: 'anywhere', userSelect: 'all' }}>
              {mfaSecret}
            </div>
            <a href={mfaOtpUri} style={{ color: 'var(--teal-400)', fontSize: 12 }}>
              Open in authenticator app on this device
            </a>
            {enrollPhase === 'setup' && (
              <Button type="primary" block style={{ marginTop: 20 }} onClick={() => setEnrollPhase('verify')}>
                I added RiskUW — continue
              </Button>
            )}
          </div>
        )}

        {error && <Alert message={error} type="error" showIcon
          style={{ marginBottom: 8, background: 'rgba(239,68,68,0.08)', border: '1px solid rgba(239,68,68,0.25)' }} />}
        {enrollRequired && !enrollLoading && !mfaSecret && (
          <Button block onClick={() => initializeEnrollment(mfaUsername, mfaSessionToken)}>
            Retry authenticator setup
          </Button>
        )}
        {(!enrollRequired || (mfaSecret && enrollPhase === 'verify')) && (
          <>
            {enrollRequired && <p style={{ color: 'var(--slate-300)', textAlign: 'center', marginTop: 24 }}>
              2. Enter the 6-digit code now shown for RiskUW in your authenticator app.
              This enables your authenticator and signs you in.
            </p>}
            <OTPInput onComplete={(code) => enrollRequired ? handleEnrollOTP(code) : handleOTP(code)} />
            <p style={{ textAlign: 'center', marginTop: 24, fontSize: 12, color: 'var(--slate-500)' }}>
              Codes refresh every 30 seconds. If a code expires, use the next one.
            </p>
          </>
        )}
        {otpLoading && <div style={{ textAlign: 'center', color: 'var(--teal-400)', fontSize: 13 }}>
          {enrollRequired ? 'Verifying & activating…' : 'Verifying…'}
        </div>}
        <div style={{ textAlign: 'center', marginTop: 16 }}>
          <button type="button"
            onClick={returnToLogin}
            style={{ background: 'none', border: 'none', color: 'var(--slate-400)', cursor: 'pointer', fontSize: 13 }}>
            Use a different account
          </button>
        </div>
      </>
    )

    /* ── forgot password ── */
    if (step === 'forgot') return (
      <>
        <BackBtn to="credentials" />
        <div style={{ marginBottom: 32 }}>
          <div style={{
            display: 'inline-flex', alignItems: 'center', justifyContent: 'center',
            width: 56, height: 56, background: 'rgba(0,212,170,0.1)',
            border: '1.5px solid rgba(0,212,170,0.3)', borderRadius: '50%', marginBottom: 20,
          }}>
            <MailOutlined style={{ fontSize: 22, color: 'var(--teal-400)' }} />
          </div>
          <h2 style={{
            fontFamily: 'var(--font-display)', fontWeight: 700,
            fontSize: 26, color: 'var(--white)', letterSpacing: '-0.02em', marginBottom: 8,
          }}>Reset your password</h2>
          <p style={{ color: 'var(--slate-400)', fontSize: 14, lineHeight: 1.6 }}>
            Enter your username or email address and we'll send you a reset link.
          </p>
        </div>

        {forgotSent ? (
          <div style={{
            background: 'rgba(0,212,170,0.06)', border: '1px solid rgba(0,212,170,0.2)',
            borderRadius: 10, padding: '20px 24px', textAlign: 'center',
          }}>
            <CheckCircleOutlined style={{ fontSize: 32, color: 'var(--teal-400)', marginBottom: 12 }} />
            <p style={{ color: 'var(--slate-200)', fontSize: 14, lineHeight: 1.7, margin: 0 }}>
              If an account exists for that username or email, a reset link has been sent.<br />
              <span style={{ color: 'var(--slate-400)', fontSize: 12 }}>Check your inbox — link expires in 30 minutes.</span>
            </p>
            <button type="button" onClick={() => { setStep('credentials'); setForgotSent(false) }}
              style={{
                marginTop: 20, background: 'none', border: 'none',
                color: 'var(--teal-400)', cursor: 'pointer', fontSize: 13,
              }}>
              ← Back to login
            </button>
          </div>
        ) : (
          <>
            {error && <Alert message={error} type="error" showIcon style={{ marginBottom: 16 }} />}
            <Form form={forgotForm} onFinish={handleForgot} layout="vertical" requiredMark={false}>
              <Form.Item name="identifier" label="Username or Email"
                rules={[{ required: true, message: 'Please enter your username or email' }]}>
                <Input prefix={<UserOutlined style={{ color: 'var(--slate-500)' }} />}
                  placeholder="your.username or email@company.com" size="large" autoComplete="username" />
              </Form.Item>
              <Button type="primary" htmlType="submit" loading={loading} size="large" block
                style={{ marginTop: 24, height: 48, fontSize: 15, fontWeight: 600 }}
                icon={<MailOutlined />}>
                Send Reset Link
              </Button>
            </Form>
          </>
        )}
      </>
    )

    /* ── reset MFA verify ── */
    if (step === 'reset_mfa') return (
      <>
        <div style={{ textAlign: 'center', marginBottom: 8 }}>
          <div style={{
            display: 'inline-flex', alignItems: 'center', justifyContent: 'center',
            width: 64, height: 64, background: 'rgba(0,212,170,0.1)',
            border: '1.5px solid rgba(0,212,170,0.3)', borderRadius: '50%', marginBottom: 20,
          }}>
            <SafetyOutlined style={{ fontSize: 26, color: 'var(--teal-400)' }} />
          </div>
          <h2 style={{
            fontFamily: 'var(--font-display)', fontWeight: 700,
            fontSize: 24, color: 'var(--white)', letterSpacing: '-0.02em', marginBottom: 8,
          }}>Verify your identity</h2>
          <p style={{ color: 'var(--slate-400)', fontSize: 14, lineHeight: 1.6 }}>
            Your account has MFA enabled.<br />
            Enter your authenticator code to continue with the password reset.
          </p>
        </div>
        {error && <Alert message={error} type="error" showIcon
          style={{ marginBottom: 8, background: 'rgba(239,68,68,0.08)', border: '1px solid rgba(239,68,68,0.25)' }} />}
        <OTPInput onComplete={handleResetMFA} />
        {otpLoading && <div style={{ textAlign: 'center', color: 'var(--teal-400)', fontSize: 13 }}>Verifying…</div>}
        <p style={{ textAlign: 'center', marginTop: 16, fontSize: 12, color: 'var(--slate-500)' }}>
          Open Google Authenticator or Authy · codes refresh every 30s
        </p>
      </>
    )

    /* ── set new password ── */
    if (step === 'reset_password') return (
      <>
        <div style={{ marginBottom: 32 }}>
          <div style={{
            display: 'inline-flex', alignItems: 'center', justifyContent: 'center',
            width: 56, height: 56, background: 'rgba(0,212,170,0.1)',
            border: '1.5px solid rgba(0,212,170,0.3)', borderRadius: '50%', marginBottom: 20,
          }}>
            <LockOutlined style={{ fontSize: 22, color: 'var(--teal-400)' }} />
          </div>
          <h2 style={{
            fontFamily: 'var(--font-display)', fontWeight: 700,
            fontSize: 26, color: 'var(--white)', letterSpacing: '-0.02em', marginBottom: 8,
          }}>Set new password</h2>
          <p style={{ color: 'var(--slate-400)', fontSize: 14 }}>
            Choose a strong password of at least 8 characters.
          </p>
        </div>
        {error && <Alert message={error} type="error" showIcon style={{ marginBottom: 16 }} />}
        <Form form={resetForm} onFinish={handleResetPassword} layout="vertical" requiredMark={false}>
          <Form.Item name="new_password" label="New Password"
            rules={[
              { required: true, message: 'Password is required' },
              { min: 8, message: 'At least 8 characters' },
            ]}>
            <Input.Password prefix={<LockOutlined style={{ color: 'var(--slate-500)' }} />}
              placeholder="New password" size="large" autoComplete="new-password" />
          </Form.Item>
          <Form.Item name="confirm_password" label="Confirm Password" style={{ marginTop: 16 }}
            rules={[{ required: true, message: 'Please confirm your password' }]}>
            <Input.Password prefix={<LockOutlined style={{ color: 'var(--slate-500)' }} />}
              placeholder="Repeat new password" size="large" autoComplete="new-password" />
          </Form.Item>
          <Button type="primary" htmlType="submit" loading={loading} size="large" block
            style={{ marginTop: 24, height: 48, fontSize: 15, fontWeight: 600 }}
            icon={<ArrowRightOutlined />} iconPosition="end">
            Reset Password
          </Button>
        </Form>
      </>
    )

    /* ── force password change after login ── */
    if (step === 'change_password') return (
      <>
        <div style={{ marginBottom: 32 }}>
          <div style={{
            display: 'inline-flex', alignItems: 'center', justifyContent: 'center',
            width: 56, height: 56, background: 'rgba(0,212,170,0.1)',
            border: '1.5px solid rgba(0,212,170,0.3)', borderRadius: '50%', marginBottom: 20,
          }}>
            <LockOutlined style={{ fontSize: 22, color: 'var(--teal-400)' }} />
          </div>
          <h2 style={{
            fontFamily: 'var(--font-display)', fontWeight: 700,
            fontSize: 26, color: 'var(--white)', letterSpacing: '-0.02em', marginBottom: 8,
          }}>Change Your Password</h2>
          <p style={{ color: 'var(--slate-400)', fontSize: 14 }}>
            Your administrator requires you to set a new password before continuing.
          </p>
        </div>
        {error && <Alert message={error} type="error" showIcon style={{ marginBottom: 16 }} />}
        <Form form={changePasswordForm} onFinish={handleChangePassword} layout="vertical" requiredMark={false}>
          <Form.Item name="new_password" label="New Password"
            rules={[
              { required: true, message: 'Password is required' },
              { min: 8, message: 'At least 8 characters' },
            ]}>
            <Input.Password prefix={<LockOutlined style={{ color: 'var(--slate-500)' }} />}
              placeholder="New password" size="large" autoComplete="new-password" />
          </Form.Item>
          <Form.Item name="confirm_password" label="Confirm Password" style={{ marginTop: 16 }}
            rules={[{ required: true, message: 'Please confirm your password' }]}>
            <Input.Password prefix={<LockOutlined style={{ color: 'var(--slate-500)' }} />}
              placeholder="Repeat new password" size="large" autoComplete="new-password" />
          </Form.Item>
          <Button type="primary" htmlType="submit" loading={loading} size="large" block
            style={{ marginTop: 24, height: 48, fontSize: 15, fontWeight: 600 }}
            icon={<ArrowRightOutlined />} iconPosition="end">
            Update Password
          </Button>
        </Form>
      </>
    )

    /* ── password changed success ── */
    if (step === 'change_done') return (
      <div style={{ textAlign: 'center' }}>
        <div style={{
          display: 'inline-flex', alignItems: 'center', justifyContent: 'center',
          width: 72, height: 72, background: 'rgba(0,212,170,0.1)',
          border: '1.5px solid rgba(0,212,170,0.3)', borderRadius: '50%', marginBottom: 24,
        }}>
          <CheckCircleOutlined style={{ fontSize: 34, color: 'var(--teal-400)' }} />
        </div>
        <h2 style={{
          fontFamily: 'var(--font-display)', fontWeight: 700,
          fontSize: 26, color: 'var(--white)', letterSpacing: '-0.02em', marginBottom: 12,
        }}>Password Updated!</h2>
        <p style={{ color: 'var(--slate-400)', fontSize: 14, lineHeight: 1.7, marginBottom: 32 }}>
          Your password has been changed successfully.<br />
          Redirecting to your workspace...
        </p>
      </div>
    )

    /* ── success ── */
    if (step === 'reset_done') return (
      <div style={{ textAlign: 'center' }}>
        <div style={{
          display: 'inline-flex', alignItems: 'center', justifyContent: 'center',
          width: 72, height: 72, background: 'rgba(0,212,170,0.1)',
          border: '1.5px solid rgba(0,212,170,0.3)', borderRadius: '50%', marginBottom: 24,
        }}>
          <CheckCircleOutlined style={{ fontSize: 34, color: 'var(--teal-400)' }} />
        </div>
        <h2 style={{
          fontFamily: 'var(--font-display)', fontWeight: 700,
          fontSize: 26, color: 'var(--white)', letterSpacing: '-0.02em', marginBottom: 12,
        }}>Password updated!</h2>
        <p style={{ color: 'var(--slate-400)', fontSize: 14, lineHeight: 1.7, marginBottom: 32 }}>
          Your password has been reset successfully.<br />
          You can now sign in with your new password.
        </p>
        <Button type="primary" size="large" block
          style={{ height: 48, fontSize: 15, fontWeight: 600 }}
          icon={<ArrowRightOutlined />} iconPosition="end"
          onClick={() => { setStep('credentials'); setResetToken('') }}>
          Go to Sign In
        </Button>
      </div>
    )

    return null
  }

  return (
    <div style={{
      display: 'flex', height: '100vh', width: '100vw',
      background: 'var(--navy-950)', overflow: 'hidden',
    }}>
      {/* ── Left panel ── */}
      <div style={{
        width: '52%', position: 'relative', overflow: 'hidden',
        background: 'linear-gradient(145deg, #060d1f 0%, #0a1e44 60%, #061828 100%)',
        display: 'flex', flexDirection: 'column', justifyContent: 'space-between',
        padding: '52px 60px',
      }}>
        <GridBg />
        <div style={{
          position: 'absolute', width: 480, height: 480, borderRadius: '50%',
          background: 'radial-gradient(circle, rgba(0,212,170,0.14) 0%, transparent 70%)',
          top: '15%', left: '-10%', pointerEvents: 'none',
        }} />
        <div style={{
          position: 'absolute', width: 320, height: 320, borderRadius: '50%',
          background: 'radial-gradient(circle, rgba(0,212,170,0.08) 0%, transparent 70%)',
          bottom: '10%', right: '5%', pointerEvents: 'none',
        }} />

        {/* Logo */}
        <div style={{ position: 'relative', zIndex: 1 }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 14, marginBottom: 64 }}>
            <ShieldIcon />
            <div>
              <div style={{
                fontFamily: 'var(--font-display)', fontWeight: 700,
                fontSize: 22, color: '#fff', letterSpacing: '-0.02em',
              }}>RiskUW</div>
              <div style={{ fontSize: 11, color: 'var(--teal-500)', letterSpacing: '0.12em', marginTop: 1 }}>
                AUTOMATED UNDERWRITING
              </div>
            </div>
          </div>
          <h1 style={{
            fontFamily: 'var(--font-display)', fontWeight: 700,
            fontSize: 40, lineHeight: 1.15, color: '#fff',
            letterSpacing: '-0.03em', maxWidth: 420,
          }}>
            Decisions at the
            <span style={{ display: 'block', color: 'var(--teal-500)', WebkitTextStroke: '0px' }}>
              speed of data.
            </span>
          </h1>
          <p style={{ marginTop: 20, color: 'var(--slate-400)', fontSize: 15, lineHeight: 1.7, maxWidth: 400 }}>
            Enterprise underwriting automation for insurance carriers —
            life, health, motor, and reinsurance in a single platform.
          </p>
        </div>

        {/* Stats */}
        <div style={{
          position: 'relative', zIndex: 1,
          display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 16,
        }}>
          {STATS.map((s) => (
            <div key={s.label} style={{
              background: 'var(--alpha-04)', border: '1px solid var(--alpha-08)',
              borderRadius: 12, padding: '18px 20px', backdropFilter: 'blur(8px)',
            }}>
              <div style={{
                fontFamily: 'var(--font-mono)', fontWeight: 600,
                fontSize: 22, color: 'var(--teal-400)', lineHeight: 1,
              }}>{s.value}</div>
              <div style={{ fontSize: 12, color: 'var(--slate-400)', marginTop: 6 }}>{s.label}</div>
            </div>
          ))}
        </div>

        <div style={{
          position: 'relative', zIndex: 1,
          fontSize: 11, color: 'var(--slate-600)', letterSpacing: '0.04em', marginTop: 32,
        }}>
          © 2025 RiskUW · riskuw.online · Secure · IRDAI-aligned
        </div>
      </div>

      {/* ── Right panel ── */}
      <div style={{
        flex: 1, display: 'flex', alignItems: 'center', justifyContent: 'center',
        background: 'var(--navy-900)', padding: '48px 40px',
      }}>
        <div style={{ width: '100%', maxWidth: 400 }}>
          {renderStep()}
        </div>
      </div>
    </div>
  )
}

