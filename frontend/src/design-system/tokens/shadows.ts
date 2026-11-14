/**
 * Design System — Shadow Tokens
 * Elevation shadows for cards, modals, dropdowns, etc.
 */

export const shadows = {
  // Card shadows
  card: {
    dark: '0 2px 16px rgba(0,0,0,0.18), 0 0 0 1px rgba(255,255,255,0.04)',
    light: '0 1px 2px rgba(15,23,42,0.06), 0 6px 20px rgba(15,23,42,0.10)',
    elevated: '0 4px 24px rgba(0,0,0,0.25), 0 0 0 1px rgba(255,255,255,0.06)',
  },

  // Modal shadows
  modal: {
    dark: '0 8px 48px rgba(0,0,0,0.4), 0 0 0 1px rgba(255,255,255,0.08)',
    light: '0 8px 48px rgba(15,23,42,0.15), 0 0 0 1px rgba(15,23,42,0.08)',
  },

  // Dropdown/popover shadows
  dropdown: {
    dark: '0 4px 24px rgba(0,0,0,0.3), 0 0 0 1px rgba(255,255,255,0.06)',
    light: '0 4px 24px rgba(15,23,42,0.12), 0 0 0 1px rgba(15,23,42,0.08)',
  },

  // Focus rings
  focus: {
    primary: '0 0 0 2px rgba(0,212,170,0.15)',
    primaryDark: '0 0 0 2px rgba(0,212,170,0.25)',
    error: '0 0 0 2px rgba(239,68,68,0.15)',
    warning: '0 0 0 2px rgba(245,158,11,0.15)',
  },

  // Glow effects
  glow: {
    teal: '0 0 24px rgba(0,212,170,0.25)',
    tealStrong: '0 0 32px rgba(0,212,170,0.4)',
    amber: '0 0 24px rgba(245,158,11,0.25)',
    red: '0 0 24px rgba(239,68,68,0.25)',
  },

  // Inner shadows (for pressed states)
  inner: {
    dark: 'inset 0 2px 4px rgba(0,0,0,0.2)',
    light: 'inset 0 2px 4px rgba(15,23,42,0.08)',
  },
} as const;

// ── CSS Variable Mappings ────────────────────────────────────────────────────
export const cssVarShadows = {
  'shadow-card': shadows.card.dark,
  'shadow-card-elevated': shadows.card.elevated,
  'shadow-modal': shadows.modal.dark,
  'shadow-dropdown': shadows.dropdown.dark,
  'shadow-glow-teal': shadows.glow.teal,
  'focus-primary': shadows.focus.primary,
  'focus-error': shadows.focus.error,
} as const;

export const cssVarShadowsLight = {
  'shadow-card': shadows.card.light,
  'shadow-card-elevated': shadows.card.elevated,
  'shadow-modal': shadows.modal.light,
  'shadow-dropdown': shadows.dropdown.light,
  'shadow-glow-teal': shadows.glow.teal,
  'focus-primary': shadows.focus.primary,
  'focus-error': shadows.focus.error,
} as const;