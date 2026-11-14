/**
 * Design System — Color Tokens
 * Single source of truth for all color values. Used by AntD ConfigProvider
 * and design system components. Mirrors globals.css :root variables.
 */

// ── Brand Colors ──────────────────────────────────────────────────────────────
export const brand = {
  navy: {
    950: '#060d1f',
    900: '#0a1628',
    800: '#0f2044',
    700: '#162b5e',
    600: '#1e3a78',
  },
  teal: {
    300: '#66e8cc',
    400: '#33ddb8',
    500: '#00d4aa',
    600: '#00b894',
  },
  amber: {
    400: '#fbbf24',
    500: '#f59e0b',
  },
  red: {
    400: '#f87171',
    500: '#ef4444',
  },
  green: {
    400: '#4ade80',
    500: '#22c55e',
  },
  purple: {
    400: '#c084fc',
  },
  slate: {
    100: '#f1f5f9',
    200: '#e2e8f0',
    300: '#cbd5e1',
    400: '#94a3b8',
    500: '#64748b',
    600: '#475569',
    700: '#334155',
  },
  white: '#ffffff',
} as const;

// ── Semantic Colors (for status, outcomes, etc.) ──────────────────────────────
export const semantic = {
  success: brand.green[500],
  warning: brand.amber[500],
  error: brand.red[500],
  info: brand.teal[500],
  primary: brand.teal[500],
  primaryHover: brand.teal[400],
  primaryActive: brand.teal[600],
} as const;

// ── Alpha Tints (translucent surfaces) ───────────────────────────────────────
// White-alpha for dark mode, Navy-alpha for light mode
export const alphaDark = {
  '01': 'rgba(255,255,255,0.01)',
  '015': 'rgba(255,255,255,0.015)',
  '02': 'rgba(255,255,255,0.02)',
  '025': 'rgba(255,255,255,0.025)',
  '03': 'rgba(255,255,255,0.03)',
  '04': 'rgba(255,255,255,0.04)',
  '05': 'rgba(255,255,255,0.05)',
  '06': 'rgba(255,255,255,0.06)',
  '07': 'rgba(255,255,255,0.07)',
  '08': 'rgba(255,255,255,0.08)',
  '09': 'rgba(255,255,255,0.09)',
  '1': 'rgba(255,255,255,0.1)',
  '12': 'rgba(255,255,255,0.12)',
  '14': 'rgba(255,255,255,0.14)',
  '15': 'rgba(255,255,255,0.15)',
  '25': 'rgba(255,255,255,0.25)',
  '35': 'rgba(255,255,255,0.35)',
  '55': 'rgba(255,255,255,0.55)',
} as const;

export const alphaLight = {
  '01': 'rgba(15,23,42,0.02)',
  '015': 'rgba(15,23,42,0.03)',
  '02': 'rgba(15,23,42,0.03)',
  '025': 'rgba(15,23,42,0.04)',
  '03': 'rgba(15,23,42,0.04)',
  '04': 'rgba(15,23,42,0.05)',
  '05': 'rgba(15,23,42,0.05)',
  '06': 'rgba(15,23,42,0.06)',
  '07': 'rgba(15,23,42,0.07)',
  '08': 'rgba(15,23,42,0.10)',
  '09': 'rgba(15,23,42,0.09)',
  '1': 'rgba(15,23,42,0.1)',
  '12': 'rgba(15,23,42,0.12)',
  '14': 'rgba(15,23,42,0.14)',
  '15': 'rgba(15,23,42,0.15)',
  '25': 'rgba(15,23,42,0.25)',
  '35': 'rgba(15,23,42,0.35)',
  '55': 'rgba(15,23,42,0.55)',
} as const;

// ── Light Theme Overrides ────────────────────────────────────────────────────
export const lightThemeOverrides = {
  // Navy surfaces invert to white/slate in light mode
  navy: {
    950: '#eef2f8',
    900: '#ffffff',
    800: '#ffffff',
    700: '#eef2f8',
    600: '#dbe4f0',
  },
  teal: {
    400: '#0d9488',
  },
  slate: {
    100: '#334155',
    200: '#334155',
    300: '#475569',
    400: '#64748b',
  },
  white: '#0f172a',
} as const;

// ── Shadow Tokens ────────────────────────────────────────────────────────────
export const shadows = {
  cardDark: '0 2px 16px rgba(0,0,0,0.18), 0 0 0 1px rgba(255,255,255,0.04)',
  cardLight: '0 1px 2px rgba(15,23,42,0.06), 0 6px 20px rgba(15,23,42,0.10)',
  glowTeal: '0 0 24px rgba(0,212,170,0.25)',
} as const;

// ── CSS Variable Names (for AntD ConfigProvider token mapping) ───────────────
export const cssVars = {
  // Brand
  'navy-950': brand.navy[950],
  'navy-900': brand.navy[900],
  'navy-800': brand.navy[800],
  'navy-700': brand.navy[700],
  'navy-600': brand.navy[600],
  'teal-500': brand.teal[500],
  'teal-400': brand.teal[400],
  'teal-300': brand.teal[300],
  'teal-600': brand.teal[600],
  'amber-400': brand.amber[400],
  'amber-500': brand.amber[500],
  'red-400': brand.red[400],
  'red-500': brand.red[500],
  'green-400': brand.green[400],
  'green-500': brand.green[500],
  'purple-400': brand.purple[400],
  'slate-100': brand.slate[100],
  'slate-200': brand.slate[200],
  'slate-300': brand.slate[300],
  'slate-400': brand.slate[400],
  'slate-500': brand.slate[500],
  'slate-600': brand.slate[600],
  'slate-700': brand.slate[700],
  'white': brand.white,

  // Alpha (dark mode defaults)
  'alpha-01': alphaDark['01'],
  'alpha-015': alphaDark['015'],
  'alpha-02': alphaDark['02'],
  'alpha-025': alphaDark['025'],
  'alpha-03': alphaDark['03'],
  'alpha-04': alphaDark['04'],
  'alpha-05': alphaDark['05'],
  'alpha-06': alphaDark['06'],
  'alpha-07': alphaDark['07'],
  'alpha-08': alphaDark['08'],
  'alpha-09': alphaDark['09'],
  'alpha-1': alphaDark['1'],
  'alpha-12': alphaDark['12'],
  'alpha-14': alphaDark['14'],
  'alpha-15': alphaDark['15'],
  'alpha-25': alphaDark['25'],
  'alpha-35': alphaDark['35'],
  'alpha-55': alphaDark['55'],

  // Fonts
  'font-display': "'Sora', sans-serif",
  'font-body': "'DM Sans', sans-serif",
  'font-mono': "'JetBrains Mono', monospace",

  // Layout
  'sidebar-w': '240px',
  'header-h': '56px',

  // Border radius
  'radius-sm': '6px',
  'radius-md': '12px',
  'radius-lg': '18px',

  // Shadows
  'shadow-card': shadows.cardDark,
  'shadow-glow-teal': shadows.glowTeal,

  // Transition
  'transition': '200ms cubic-bezier(0.4, 0, 0.2, 1)',
} as const;

// ── Light Mode CSS Variables ─────────────────────────────────────────────────
export const cssVarsLight = {
  ...cssVars,
  'navy-950': lightThemeOverrides.navy[950],
  'navy-900': lightThemeOverrides.navy[900],
  'navy-800': lightThemeOverrides.navy[800],
  'navy-700': lightThemeOverrides.navy[700],
  'navy-600': lightThemeOverrides.navy[600],
  'teal-400': lightThemeOverrides.teal[400],
  'slate-100': lightThemeOverrides.slate[100],
  'slate-200': lightThemeOverrides.slate[200],
  'slate-300': lightThemeOverrides.slate[300],
  'slate-400': lightThemeOverrides.slate[400],
  'white': lightThemeOverrides.white,
  'alpha-01': alphaLight['01'],
  'alpha-015': alphaLight['015'],
  'alpha-02': alphaLight['02'],
  'alpha-025': alphaLight['025'],
  'alpha-03': alphaLight['03'],
  'alpha-04': alphaLight['04'],
  'alpha-05': alphaLight['05'],
  'alpha-06': alphaLight['06'],
  'alpha-07': alphaLight['07'],
  'alpha-08': alphaLight['08'],
  'alpha-09': alphaLight['09'],
  'alpha-1': alphaLight['1'],
  'alpha-12': alphaLight['12'],
  'alpha-14': alphaLight['14'],
  'alpha-15': alphaLight['15'],
  'alpha-25': alphaLight['25'],
  'alpha-35': alphaLight['35'],
  'alpha-55': alphaLight['55'],
  'shadow-card': shadows.cardLight,
} as const;

// ── Outcome Colors (from EvaluatePage OUTCOME_CONFIG) ─────────────────────────
export const outcomeColors = {
  APPROVE: '#22c55e',
  DECLINE: '#ef4444',
  REFER: '#f59e0b',
  FLAT_EXTRA: '#00d4aa',
  TABLE_RATING: '#c084fc',
  DEBIT_ONLY: '#3b82f6',
} as const;

// ── Status Colors ────────────────────────────────────────────────────────────
export const statusColors = {
  DRAFT: brand.slate[500],
  IN_REVIEW: brand.amber[500],
  APPROVED: brand.teal[500],
  DEPLOYED: brand.green[500],
  ARCHIVED: brand.red[500],
} as const;