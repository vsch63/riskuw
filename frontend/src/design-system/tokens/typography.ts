/**
 * Design System — Typography Tokens
 * Font families, sizes, weights, line heights, and letter spacing.
 */

export const fontFamily = {
  display: "'Sora', sans-serif",
  body: "'DM Sans', sans-serif",
  mono: "'JetBrains Mono', monospace",
} as const;

export const fontSize = {
  xs: '10px',   // 0.625rem
  sm: '11px',   // 0.6875rem
  base: '12px', // 0.75rem
  md: '13px',   // 0.8125rem
  lg: '14px',   // 0.875rem
  xl: '16px',   // 1rem
  '2xl': '18px', // 1.125rem
  '3xl': '20px', // 1.25rem
  '4xl': '24px', // 1.5rem
  '5xl': '30px', // 1.875rem
  '6xl': '36px', // 2.25rem
  '7xl': '48px', // 3rem
} as const;

export const fontWeight = {
  normal: 400,
  medium: 500,
  semibold: 600,
  bold: 700,
} as const;

export const lineHeight = {
  tight: 1.1,
  snug: 1.25,
  normal: 1.5,
  relaxed: 1.625,
  loose: 2,
} as const;

export const letterSpacing = {
  tighter: '-0.05em',
  tight: '-0.02em',
  normal: '0',
  wide: '0.02em',
  wider: '0.04em',
  widest: '0.08em',
  uppercase: '0.08em', // for uppercase text
} as const;

// ── Semantic Typography Styles ───────────────────────────────────────────────
export const typography = {
  // Page titles
  pageTitle: {
    fontFamily: fontFamily.display,
    fontSize: fontSize['3xl'],
    fontWeight: fontWeight.bold,
    lineHeight: lineHeight.tight,
    letterSpacing: letterSpacing.tight,
    color: 'var(--slate-200)',
  },

  // Section titles (uppercase, small)
  sectionTitle: {
    fontFamily: fontFamily.body,
    fontSize: fontSize.sm,
    fontWeight: fontWeight.semibold,
    lineHeight: lineHeight.normal,
    letterSpacing: letterSpacing.uppercase,
    textTransform: 'uppercase' as const,
    color: '#6b7280',
    marginBottom: '14px',
  },

  // Card titles
  cardTitle: {
    fontFamily: fontFamily.display,
    fontSize: fontSize.lg,
    fontWeight: fontWeight.semibold,
    lineHeight: lineHeight.snug,
    letterSpacing: letterSpacing.tight,
    color: 'var(--slate-200)',
  },

  // Body text
  body: {
    fontFamily: fontFamily.body,
    fontSize: fontSize.lg,
    fontWeight: fontWeight.normal,
    lineHeight: lineHeight.relaxed,
    color: 'var(--white)',
  },

  // Small body text
  bodySm: {
    fontFamily: fontFamily.body,
    fontSize: fontSize.base,
    fontWeight: fontWeight.normal,
    lineHeight: lineHeight.relaxed,
    color: 'var(--slate-300)',
  },

  // Muted text
  muted: {
    fontFamily: fontFamily.body,
    fontSize: fontSize.sm,
    fontWeight: fontWeight.normal,
    lineHeight: lineHeight.normal,
    color: '#6b7280',
  },

  // Form labels
  label: {
    fontFamily: fontFamily.body,
    fontSize: fontSize.base,
    fontWeight: fontWeight.medium,
    lineHeight: lineHeight.normal,
    letterSpacing: letterSpacing.wide,
    textTransform: 'uppercase' as const,
    color: 'var(--slate-300)',
  },

  // Input text
  input: {
    fontFamily: fontFamily.body,
    fontSize: fontSize.lg,
    fontWeight: fontWeight.normal,
    lineHeight: lineHeight.normal,
    color: 'var(--white)',
  },

  // Mono text (code, IDs)
  mono: {
    fontFamily: fontFamily.mono,
    fontSize: fontSize.base,
    fontWeight: fontWeight.semibold,
    lineHeight: lineHeight.normal,
    color: 'var(--teal-500)',
  },

  // Mono small
  monoSm: {
    fontFamily: fontFamily.mono,
    fontSize: fontSize.sm,
    fontWeight: fontWeight.semibold,
    lineHeight: lineHeight.normal,
    color: 'var(--teal-500)',
  },

  // Button text
  button: {
    fontFamily: fontFamily.body,
    fontSize: fontSize.lg,
    fontWeight: fontWeight.semibold,
    lineHeight: lineHeight.normal,
    letterSpacing: letterSpacing.wide,
  },

  // Button small
  buttonSm: {
    fontFamily: fontFamily.body,
    fontSize: fontSize.base,
    fontWeight: fontWeight.semibold,
    lineHeight: lineHeight.normal,
    letterSpacing: letterSpacing.wide,
  },

  // Table header
  tableHeader: {
    fontFamily: fontFamily.body,
    fontSize: fontSize.sm,
    fontWeight: fontWeight.semibold,
    lineHeight: lineHeight.normal,
    letterSpacing: letterSpacing.uppercase,
    textTransform: 'uppercase' as const,
    color: '#6b7280',
  },

  // Table cell
  tableCell: {
    fontFamily: fontFamily.body,
    fontSize: fontSize.base,
    fontWeight: fontWeight.normal,
    lineHeight: lineHeight.normal,
    color: 'var(--white)',
  },

  // Badge/Tag
  badge: {
    fontFamily: fontFamily.mono,
    fontSize: fontSize.xs,
    fontWeight: fontWeight.semibold,
    lineHeight: lineHeight.normal,
    letterSpacing: letterSpacing.wide,
  },

  // Tooltip
  tooltip: {
    fontFamily: fontFamily.body,
    fontSize: fontSize.base,
    fontWeight: fontWeight.normal,
    lineHeight: lineHeight.normal,
  },

  // Help text
  help: {
    fontFamily: fontFamily.body,
    fontSize: fontSize.xs,
    fontWeight: fontWeight.normal,
    lineHeight: lineHeight.normal,
    color: '#6b7280',
  },
} as const;