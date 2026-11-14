/**
 * Design System — useTheme Hook
 * Re-exports from ThemeProvider for backward compatibility.
 * New code should use ThemeProvider and useTheme from there.
 */

import { useTheme as useThemeContext, ThemeProvider, useResolvedTheme, useThemeMode } from '../ThemeProvider';

export { ThemeProvider, useResolvedTheme, useThemeMode };

// Re-export with compatible API
export function useTheme() {
  const { theme, resolvedTheme, setTheme, toggleTheme, systemTheme } = useThemeContext();

  return {
    theme: resolvedTheme, // Return resolved theme for backward compat
    mode: theme, // Raw mode (light/dark/system)
    resolvedTheme,
    setTheme,
    toggleTheme,
    setLight: () => setTheme('light'),
    setDark: () => setTheme('dark'),
    systemTheme,
    mounted: true,
  };
}