/**
 * Design System — Border Radius Tokens
 * Consistent rounded corners across all components.
 */

export const borderRadius = {
  none: '0',
  xs: '2px',
  sm: '6px',
  md: '10px',
  lg: '12px',
  xl: '18px',
  '2xl': '24px',
  full: '9999px',
} as const;

// ── Semantic Radius Aliases ──────────────────────────────────────────────────
export const radius = {
  none: borderRadius.none,
  button: borderRadius.sm,       // 6px
  input: borderRadius.sm,        // 6px
  card: borderRadius.md,         // 10px
  cardLg: borderRadius.lg,       // 12px
  modal: borderRadius.xl,        // 18px
  badge: borderRadius.full,      // pill
  tooltip: borderRadius.sm,      // 6px
  dropdown: borderRadius.lg,     // 12px
  table: borderRadius.xs,        // 2px
  avatar: borderRadius.full,     // circle
  checkbox: borderRadius.xs,     // 2px
} as const;

// ── CSS Variable Mappings ────────────────────────────────────────────────────
export const cssVarRadius = {
  'radius-sm': borderRadius.sm,
  'radius-md': borderRadius.md,
  'radius-lg': borderRadius.lg,
} as const;