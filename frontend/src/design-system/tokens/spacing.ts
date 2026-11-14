/**
 * Design System — Spacing Tokens
 * Consistent spacing scale based on 4px base unit.
 */

export const spacing = {
  0: '0',
  1: '4px',   // 0.25rem
  2: '8px',   // 0.5rem
  3: '12px',  // 0.75rem
  4: '16px',  // 1rem
  5: '20px',  // 1.25rem
  6: '24px',  // 1.5rem
  7: '28px',  // 1.75rem
  8: '32px',  // 2rem
  9: '36px',  // 2.25rem
  10: '40px', // 2.5rem
  11: '44px', // 2.75rem
  12: '48px', // 3rem
  14: '56px', // 3.5rem
  16: '64px', // 4rem
  20: '80px', // 5rem
  24: '96px', // 6rem
  28: '112px', // 7rem
  32: '128px', // 8rem
} as const;

// ── Semantic Spacing Aliases ─────────────────────────────────────────────────
export const space = {
  none: spacing[0],
  xs: spacing[1],
  sm: spacing[2],
  md: spacing[4],
  lg: spacing[6],
  xl: spacing[8],
  '2xl': spacing[12],
  '3xl': spacing[16],
  '4xl': spacing[24],
} as const;

// ── Component-Specific Spacing ───────────────────────────────────────────────
export const componentSpace = {
  // Page layout
  pagePadding: spacing[6],      // 24px
  pagePaddingMobile: spacing[4], // 16px
  pageGap: spacing[6],           // 24px
  sectionGap: spacing[8],        // 32px

  // Card
  cardPadding: spacing[5],       // 20px
  cardPaddingSm: spacing[4],     // 16px
  cardGap: spacing[4],           // 16px

  // Form
  formItemGap: spacing[3],       // 12px
  formLabelGap: spacing[1],      // 4px
  formGroupGap: spacing[5],      // 20px

  // Table
  cellPadding: spacing[3],       // 12px
  cellPaddingSm: spacing[2],     // 8px
  rowHoverBg: 'var(--alpha-03)', // handled by CSS

  // Button
  buttonPaddingX: spacing[4],    // 16px
  buttonPaddingY: spacing[2],    // 8px
  buttonPaddingXSm: spacing[3],  // 12px
  buttonPaddingYSm: spacing[1],  // 4px
  buttonGap: spacing[2],         // 8px

  // Modal
  modalPadding: spacing[6],      // 24px
  modalHeaderGap: spacing[4],    // 16px

  // Tabs
  tabGap: spacing[1],            // 4px

  // Grid
  gridGap: spacing[4],           // 16px
  gridGapSm: spacing[3],         // 12px
} as const;

// ── Layout Constants ─────────────────────────────────────────────────────────
export const layout = {
  sidebarWidth: '240px',
  sidebarWidthCollapsed: '64px',
  headerHeight: '56px',
  contentMaxWidth: '1200px',
  containerPadding: spacing[6], // 24px
} as const;