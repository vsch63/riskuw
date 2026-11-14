/**
 * Design System — useAnimation Hook
 * Framer Motion animation presets and helpers.
 */

import { Variants, Transition } from 'framer-motion';
import { useReducedMotion } from './useMediaQuery';

export const transitions = {
  // Standard transitions
  fast: { duration: 0.12, ease: [0.4, 0, 0.2, 1] } as Transition,
  normal: { duration: 0.2, ease: [0.4, 0, 0.2, 1] } as Transition,
  slow: { duration: 0.3, ease: [0.4, 0, 0.2, 1] } as Transition,

  // Specific component transitions
  sidebar: { duration: 0.22, ease: [0.4, 0, 0.2, 1] } as Transition,
  modal: { duration: 0.18, ease: [0.4, 0, 0.2, 1] } as Transition,
  toast: { duration: 0.25, ease: [0.4, 0, 0.2, 1] } as Transition,
  tooltip: { duration: 0.12, ease: [0.4, 0, 0.2, 1] } as Transition,

  // Spring transitions
  spring: { type: 'spring', stiffness: 300, damping: 30 } as Transition,
  springSoft: { type: 'spring', stiffness: 200, damping: 25 } as Transition,
  springBouncy: { type: 'spring', stiffness: 400, damping: 18 } as Transition,

  // Stagger
  stagger: (delay = 0.05) => ({ delay }) as Transition,
} as const;

// ── Page Transition Variants ─────────────────────────────────────────────────
export const pageVariants: Variants = {
  initial: { opacity: 0, x: 20 },
  animate: { opacity: 1, x: 0, transition: transitions.normal },
  exit: { opacity: 0, x: -20, transition: transitions.fast },
};

// ── Modal Variants ───────────────────────────────────────────────────────────
export const modalVariants: Variants = {
  initial: { opacity: 0, scale: 0.96, y: 20 },
  animate: { opacity: 1, scale: 1, y: 0, transition: transitions.modal },
  exit: { opacity: 0, scale: 0.96, y: 20, transition: transitions.fast },
};

export const modalBackdropVariants: Variants = {
  initial: { opacity: 0 },
  animate: { opacity: 1, transition: { duration: 0.15 } },
  exit: { opacity: 0, transition: { duration: 0.1 } },
};

// ── Sidebar Variants ─────────────────────────────────────────────────────────
export const sidebarVariants: Variants = {
  open: { width: '240px', transition: transitions.sidebar },
  closed: { width: '64px', transition: transitions.sidebar },
};

// ── Toast Variants ───────────────────────────────────────────────────────────
export const toastVariants: Variants = {
  initial: { opacity: 0, x: 100 },
  animate: { opacity: 1, x: 0, transition: transitions.toast },
  exit: { opacity: 0, x: 100, transition: transitions.fast },
};

// ── List Item Variants (staggered) ───────────────────────────────────────────
export const listItemVariants: Variants = {
  initial: { opacity: 0, y: 10 },
  animate: (i: number) => ({
    opacity: 1,
    y: 0,
    transition: { ...transitions.normal, delay: i * 0.05 },
  }),
  exit: { opacity: 0, y: -10, transition: transitions.fast },
};

export const listContainerVariants: Variants = {
  initial: {},
  animate: { transition: { staggerChildren: 0.05 } },
  exit: { transition: { staggerChildren: 0.02, staggerDirection: -1 } },
};

// ── Card Hover Variants ──────────────────────────────────────────────────────
export const cardHoverVariants: Variants = {
  rest: { y: 0, boxShadow: 'var(--shadow-card)' },
  hover: {
    y: -2,
    boxShadow: 'var(--shadow-card-elevated)',
    transition: transitions.fast,
  },
  tap: { scale: 0.98, transition: { duration: 0.08 } },
};

// ── Button Variants ──────────────────────────────────────────────────────────
export const buttonVariants: Variants = {
  rest: { scale: 1 },
  hover: { scale: 1.01, transition: transitions.fast },
  tap: { scale: 0.98, transition: { duration: 0.08 } },
};

// ── Fade Variants ────────────────────────────────────────────────────────────
export const fadeVariants: Variants = {
  initial: { opacity: 0 },
  animate: { opacity: 1, transition: transitions.normal },
  exit: { opacity: 0, transition: transitions.fast },
};

export const fadeUpVariants: Variants = {
  initial: { opacity: 0, y: 16 },
  animate: { opacity: 1, y: 0, transition: transitions.normal },
  exit: { opacity: 0, y: -16, transition: transitions.fast },
};

// ── Scale Variants ───────────────────────────────────────────────────────────
export const scaleVariants: Variants = {
  initial: { opacity: 0, scale: 0.9 },
  animate: { opacity: 1, scale: 1, transition: transitions.spring },
  exit: { opacity: 0, scale: 0.9, transition: transitions.fast },
};

// ── Hook for reduced motion ──────────────────────────────────────────────────
export function useAnimation() {
  const reducedMotion = useReducedMotion();

  const getTransition = (key: keyof typeof transitions): Transition => {
    if (reducedMotion) return { duration: 0.01 };
    return transitions[key];
  };

  const getVariants = <T extends Variants>(variants: T): T => {
    if (reducedMotion) {
      // Return instant variants
      const instant: Variants = {};
      for (const key of Object.keys(variants)) {
        instant[key] = { transition: { duration: 0.01 } };
      }
      return instant as T;
    }
    return variants;
  };

  return { reducedMotion, getTransition, getVariants, transitions };
}

// ── Stagger helper ───────────────────────────────────────────────────────────
export function stagger(delay = 0.05): Transition {
  return { delay };
}

export function staggerChildren(delay = 0.05): Transition {
  return { staggerChildren: delay };
}