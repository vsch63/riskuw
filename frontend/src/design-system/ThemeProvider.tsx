/**
 * Design System — ThemeProvider
 * Context provider for theme state with localStorage persistence and system preference detection.
 */

import React, { createContext, useContext, useEffect, useMemo, useState, useCallback } from 'react';
import { DSThemeMode } from './components/organisms/DSThemeToggle';

export interface ThemeContextValue {
  /** Current theme mode (light/dark/system) */
  theme: DSThemeMode;
  /** Resolved theme (light/dark) */
  resolvedTheme: 'light' | 'dark';
  /** Set theme mode */
  setTheme: (mode: DSThemeMode) => void;
  /** Toggle between light/dark */
  toggleTheme: () => void;
  /** System preference */
  systemTheme: 'light' | 'dark';
}

const ThemeContext = createContext<ThemeContextValue | null>(null);

interface ThemeProviderProps {
  children: React.ReactNode;
  /** Default theme mode */
  defaultMode?: DSThemeMode;
  /** Storage key */
  storageKey?: string;
  /** Attribute on html element */
  attribute?: 'class' | 'data-theme';
  /** Enable system preference detection */
  enableSystem?: boolean;
  /** Disable transitions on theme change */
  disableTransitionOnChange?: boolean;
}

export function ThemeProvider({
  children,
  defaultMode = 'system',
  storageKey = 'riskuw-theme',
  attribute = 'data-theme',
  enableSystem = true,
  disableTransitionOnChange = false,
}: ThemeProviderProps) {
  const [theme, setThemeState] = useState<DSThemeMode>(() => {
    if (typeof window === 'undefined') return defaultMode;
    try {
      const stored = localStorage.getItem(storageKey);
      if (stored) return JSON.parse(stored) as DSThemeMode;
    } catch {
      // ignore
    }
    return defaultMode;
  });

  const [systemTheme, setSystemTheme] = useState<'light' | 'dark'>('dark');
  const [mounted, setMounted] = useState(false);

  // Detect system preference
  useEffect(() => {
    setMounted(true);

    if (!enableSystem) {
      setSystemTheme('dark');
      return;
    }

    const mediaQuery = window.matchMedia('(prefers-color-scheme: dark)');
    const handleChange = (e: MediaQueryListEvent) => {
      setSystemTheme(e.matches ? 'dark' : 'light');
    };

    setSystemTheme(mediaQuery.matches ? 'dark' : 'light');
    mediaQuery.addEventListener('change', handleChange);

    return () => mediaQuery.removeEventListener('change', handleChange);
  }, [enableSystem]);

  // Apply theme to document
  useEffect(() => {
    if (!mounted) return;

    const resolved = theme === 'system' ? systemTheme : theme;
    const root = document.documentElement;

    if (disableTransitionOnChange) {
      root.style.transition = 'none';
    }

    if (attribute === 'class') {
      root.classList.remove('light', 'dark');
      root.classList.add(resolved);
    } else {
      root.setAttribute(attribute, resolved);
    }

    // Update meta theme-color for mobile browsers
    const metaThemeColor = document.querySelector('meta[name="theme-color"]');
    if (metaThemeColor) {
      metaThemeColor.setAttribute('content', resolved === 'dark' ? '#0f172a' : '#ffffff');
    }

    if (disableTransitionOnChange) {
      // Force reflow
      root.offsetHeight;
      root.style.transition = '';
    }
  }, [theme, systemTheme, mounted, attribute, disableTransitionOnChange]);

  // Persist theme to localStorage
  useEffect(() => {
    if (!mounted) return;
    try {
      localStorage.setItem(storageKey, JSON.stringify(theme));
    } catch {
      // ignore
    }
  }, [theme, storageKey, mounted]);

  const setTheme = useCallback((mode: DSThemeMode) => {
    setThemeState(mode);
  }, []);

  const toggleTheme = useCallback(() => {
    setThemeState((prev) => {
      if (prev === 'system') {
        return systemTheme === 'dark' ? 'light' : 'dark';
      }
      return prev === 'dark' ? 'light' : 'dark';
    });
  }, [systemTheme]);

  const resolvedTheme = theme === 'system' ? systemTheme : theme;

  const value = useMemo<ThemeContextValue>(
    () => ({
      theme,
      resolvedTheme,
      setTheme,
      toggleTheme,
      systemTheme,
    }),
    [theme, resolvedTheme, setTheme, toggleTheme, systemTheme]
  );

  if (!mounted) {
    return (
      <ThemeContext.Provider value={value}>
        <div style={{ visibility: 'hidden' }}>{children}</div>
      </ThemeContext.Provider>
    );
  }

  return <ThemeContext.Provider value={value}>{children}</ThemeContext.Provider>;
}

export function useTheme(): ThemeContextValue {
  const context = useContext(ThemeContext);
  if (!context) {
    throw new Error('useTheme must be used within a ThemeProvider');
  }
  return context;
}

// Hook for accessing just the resolved theme
export function useResolvedTheme(): 'light' | 'dark' {
  return useTheme().resolvedTheme;
}

// Hook for accessing theme mode
export function useThemeMode(): DSThemeMode {
  return useTheme().theme;
}

export { ThemeContext, ThemeProvider as default };