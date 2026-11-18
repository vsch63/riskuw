import { useEffect, useState } from 'react'
import { Spin } from 'antd'
import {
  ThunderboltOutlined, CheckCircleOutlined,
  CloseCircleOutlined, SwapOutlined,
} from '@ant-design/icons'
import { uwAPI } from '../api/client'
import { useCurrency } from '../context/CurrencyContext'
import type { QueueCase } from '../types'
import { useNavigate } from 'react-router-dom'

const METRIC_ICONS: Record<string, React.ReactNode> = {
  total:    <ThunderboltOutlined />,
  approved: <CheckCircleOutlined />,
  declined: <CloseCircleOutlined />,
  referred: <SwapOutlined />,
}

interface Metrics {
  total: number; approved: number; declined: number;
  referred: number; errored?: number; stp_rate: number;
}

// Lightweight inline-SVG trend line + soft area fill. No chart dependency;
// colors come from the metric token so it matches the theme in both modes.
function Sparkline({ data, color, width = 92, height = 34 }: {
  data: number[]; color: string; width?: number; height?: number
}) {
  if (!data || data.length < 2) return null
  const max = Math.max(...data)
  const min = Math.min(...data)
  const range = Math.max(max - min, 1)
  const pts = data.map((v, i) => {
    const x = (i / (data.length - 1)) * (width - 4) + 2
    const y = height - 3 - ((v - min) / range) * (height - 6)
    return [x, y] as const
  })
  const line = pts.map(([x, y], i) => `${i === 0 ? 'M' : 'L'}${x.toFixed(1)},${y.toFixed(1)}`).join(' ')
  const area = `${line} L${width - 2},${height} L2,${height} Z`
  const gid = `spark-${color.replace(/[^a-z0-9]/gi, '')}`
  return (
    <svg width={width} height={height} viewBox={`0 0 ${width} ${height}`} style={{ display: 'block' }}>
      <defs>
        <linearGradient id={gid} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor={color} stopOpacity="0.22" />
          <stop offset="100%" stopColor={color} stopOpacity="0" />
        </linearGradient>
      </defs>
      <path d={area} fill={`url(#${gid})`} />
      <path d={line} fill="none" stroke={color} strokeWidth="1.8"
        strokeLinejoin="round" strokeLinecap="round" />
    </svg>
  )
}

function MetricCard({ label, value, icon, color, series, delta }: {
  label: string; value: string | number; icon: React.ReactNode; color: string;
  series?: number[]; delta?: number | null;
}) {
  const deltaTxt = delta == null ? null
    : delta > 0 ? { s: `▲ ${delta.toFixed(1)}%`, c: '#22c55e' }
    : delta < 0 ? { s: `▼ ${Math.abs(delta).toFixed(1)}%`, c: '#ef4444' }
    : { s: '0.0%', c: 'var(--slate-500)' }
  return (
    <div className="risk-card" style={{
      background: 'var(--alpha-03)',
      border: '1px solid var(--alpha-08)',
      borderRadius: 14, padding: '18px 20px',
      display: 'flex', alignItems: 'center', gap: 14,
    }}>
      <div style={{
        width: 42, height: 42, borderRadius: 11,
        background: `${color}18`,
        border: `1.5px solid ${color}30`,
        display: 'flex', alignItems: 'center', justifyContent: 'center',
        fontSize: 18, color, flexShrink: 0,
      }}>
        {icon}
      </div>
      <div style={{ flex: 1, minWidth: 0 }}>
        <div style={{ display: 'flex', alignItems: 'baseline', gap: 8 }}>
          <span style={{
            fontFamily: 'var(--font-mono)', fontSize: 24,
            fontWeight: 700, color: 'var(--white)', lineHeight: 1,
          }}>
            {value}
          </span>
          {deltaTxt && (
            <span style={{
              fontSize: 10.5, fontFamily: 'var(--font-mono)',
              fontWeight: 700, color: deltaTxt.c,
            }}>
              {deltaTxt.s}
            </span>
          )}
        </div>
        <div style={{ fontSize: 11, color: 'var(--slate-500)', marginTop: 4 }}>{label}</div>
      </div>
      {series && series.length >= 2 && (
        <div style={{ flexShrink: 0 }}>
          <Sparkline data={series} color={color} />
        </div>
      )}
    </div>
  )
}

export default function DashboardPage() {
  const { fmt } = useCurrency()
  const [cases, setCases] = useState<QueueCase[]>([])
  const [metrics, setMetrics] = useState<Metrics>({ total: 0, approved: 0, declined: 0, referred: 0, stp_rate: 0 })
  const [trend, setTrend] = useState<{ series: Record<string, number[]>; deltas: Record<string, number | null> }>({
    series: {}, deltas: {},
  })
  const [loading, setLoading] = useState(true)
  const navigate = useNavigate()

  useEffect(() => {
    const token = localStorage.getItem('riskuw_token')

    // Aggregate stats across single-evaluate + batch records, plus the 14-day
    // trend series + 7-day deltas that power the sparkline metric cards.
    fetch('/api/underwriting/dashboard-stats', { headers: { Authorization: `Bearer ${token}` } })
      .then(r => r.json())
      .then(d => {
        setMetrics({
          total:    d.total    ?? 0,
          approved: d.approved ?? 0,
          declined: d.declined ?? 0,
          referred: d.referred ?? 0,
          stp_rate: d.stp_rate ?? 0,
        })
        if (Array.isArray(d.series)) {
          setTrend({
            series: {
              total:    d.series.map((s: any) => s.total ?? 0),
              approved: d.series.map((s: any) => s.approved ?? 0),
              declined: d.series.map((s: any) => s.declined ?? 0),
              referred: d.series.map((s: any) => s.referred ?? 0),
              errored:  d.series.map((s: any) => s.errored ?? 0),
            },
            deltas: d.deltas ?? {},
          })
        }
      })
      .catch((err) => {
        console.error('Dashboard fetch failed:', err)
      })

    // Recent decisions list (single-evaluate only)
    uwAPI.getCases(8)
      .then((r) => {
        const data = Array.isArray(r.data) ? r.data : (r.data.cases ?? r.data.items ?? [])
        setCases(data)
      })
      .catch((err) => {
        console.error('Recent cases fetch failed:', err)
      })
      .finally(() => setLoading(false))
  }, [])

  const recent = [...cases].reverse().slice(0, 8)

  return (
    <div style={{ padding: '32px 36px', maxWidth: 1100 }}>
      <div style={{ marginBottom: 28 }}>
        <h1 style={{
          fontFamily: 'var(--font-display)', fontWeight: 700,
          fontSize: 22, color: 'var(--white)', margin: 0, letterSpacing: '-0.02em',
        }}>
          Dashboard
        </h1>
        <p style={{ color: 'var(--slate-500)', fontSize: 13, marginTop: 4, marginBottom: 0 }}>
          Platform overview · live from API · includes single-evaluate + batch decisions
        </p>
      </div>

      {loading ? (
        <div style={{ display: 'flex', justifyContent: 'center', paddingTop: 80 }}>
          <Spin size="large" />
        </div>
      ) : (
        <>
          <div style={{
            display: 'grid', gridTemplateColumns: 'repeat(5, 1fr)',
            gap: 16, marginBottom: 32,
          }}>
            <MetricCard label="Total Decisions" value={metrics.total} icon={<ThunderboltOutlined />} color="#00d4aa"
              series={trend.series.total} delta={trend.deltas.total} />
            <MetricCard label="Approved" value={metrics.approved} icon={<CheckCircleOutlined />} color="#22c55e"
              series={trend.series.approved} delta={trend.deltas.approved} />
            <MetricCard label="Declined" value={metrics.declined} icon={<CloseCircleOutlined />} color="#ef4444"
              series={trend.series.declined} delta={trend.deltas.declined} />
            <MetricCard label="Referred" value={metrics.referred} icon={<SwapOutlined />} color="#fbbf24"
              series={trend.series.referred} delta={trend.deltas.referred} />
            <MetricCard label="Errored" value={metrics.errored ?? 0} icon={<CloseCircleOutlined />} color="#94a3b8"
              series={trend.series.errored} delta={trend.deltas.errored} />
          </div>

          {/* STP rate bar */}
          <div className="risk-card" style={{
            background: 'var(--alpha-03)',
            border: '1px solid var(--alpha-08)',
            borderRadius: 14, padding: '20px 24px', marginBottom: 28,
          }}>
            <div style={{
              display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 12,
            }}>
              <span style={{ fontSize: 13, color: 'var(--slate-300)', fontWeight: 500 }}>
                Approval / STP rate
              </span>
              <span style={{
                fontFamily: 'var(--font-mono)', fontSize: 20,
                fontWeight: 700, color: '#00d4aa',
              }}>
                {metrics.stp_rate}%
              </span>
            </div>
            <div style={{ height: 8, background: 'var(--alpha-07)', borderRadius: 4, overflow: 'hidden' }}>
              <div style={{
                height: '100%', width: `${metrics.stp_rate}%`,
                background: 'linear-gradient(90deg, #00d4aa, #22c55e)',
                borderRadius: 4, transition: 'width 1s ease',
              }} />
            </div>
          </div>

          {/* Recent cases */}
          {recent.length > 0 && (
            <div className="risk-card" style={{
              background: 'var(--alpha-03)',
              border: '1px solid var(--alpha-08)',
              borderRadius: 14, overflow: 'hidden',
            }}>
              <div style={{
                padding: '16px 22px', borderBottom: '1px solid var(--alpha-07)',
                display: 'flex', justifyContent: 'space-between', alignItems: 'center',
              }}>
                <span style={{ fontWeight: 600, color: 'var(--white)', fontSize: 14 }}>Recent Decisions</span>
                <button
                  onClick={() => navigate('/cases')}
                  style={{
                    background: 'none', border: 'none', color: 'var(--teal-400)',
                    cursor: 'pointer', fontSize: 12,
                  }}
                >
                  View all →
                </button>
              </div>
              {recent.map((c, i) => {
                const oc = c.outcome ?? '—'
                const col = oc.includes('APPROVED') ? '#22c55e'
                  : oc.includes('DECLIN') ? '#ef4444'
                  : oc.includes('REFER') ? '#fbbf24' : '#c084fc'
                return (
                  <div key={c.id ?? i} style={{
                    display: 'flex', alignItems: 'center',
                    padding: '11px 22px',
                    borderBottom: i < recent.length - 1 ? '1px solid var(--alpha-05)' : 'none',
                    gap: 16,
                  }}>
                    <div style={{
                      width: 8, height: 8, borderRadius: '50%', background: col, flexShrink: 0,
                    }} />
                    <div style={{ flex: 1, minWidth: 0 }}>
                      <div style={{ fontSize: 13, color: 'var(--white)', fontWeight: 500 }}>
                        {c.applicant_ref ?? c.id}
                      </div>
                      <div style={{ fontSize: 11, color: 'var(--slate-500)' }}>
                        {c.product_code} · {c.face_amount ? fmt(c.face_amount) : '—'}
                      </div>
                    </div>
                    <span style={{
                      fontSize: 10, fontFamily: 'var(--font-mono)', fontWeight: 700,
                      color: col, letterSpacing: '0.06em',
                    }}>
                      {oc}
                    </span>
                  </div>
                )
              })}
            </div>
          )}

          {/* CTA */}
          <div style={{
            marginTop: 24, display: 'flex', justifyContent: 'center',
          }}>
            <button
              onClick={() => navigate('/evaluate')}
              style={{
                background: 'rgba(0,212,170,0.1)',
                border: '1.5px solid rgba(0,212,170,0.3)',
                borderRadius: 10, padding: '12px 28px',
                color: 'var(--teal-400)', cursor: 'pointer',
                fontFamily: 'var(--font-display)', fontWeight: 600, fontSize: 14,
                display: 'flex', alignItems: 'center', gap: 8,
              }}
            >
              <ThunderboltOutlined /> Evaluate a new application
            </button>
          </div>
        </>
      )}
    </div>
  )
}
