import type { ThemeConfig } from 'antd'
import { theme } from 'antd'

export type { ThemeMode } from './context/ThemeModeProvider'

const baseTokens = {
  borderRadius: 8,
  fontFamily: "'DM Sans', sans-serif",
  colorError: '#ef4444',
  colorSuccess: '#22c55e',
  colorWarning: '#f59e0b',
  colorInfo: '#00d4aa',
}

const darkTokens = {
  colorPrimary: '#00d4aa',
  colorBgBase: '#060d1f',
  colorBgContainer: '#0f2044',
  colorBgElevated: '#0f2044',
  colorBorder: 'rgba(255,255,255,0.12)',
  colorText: '#ffffff',
  colorTextSecondary: '#94a3b8',
  colorTextPlaceholder: '#475569',
  colorLink: '#00d4aa',
}

const lightTokens = {
  colorPrimary: '#00a387',
  colorBgBase: '#f5f7fb',
  colorBgContainer: '#ffffff',
  colorBgElevated: '#ffffff',
  colorBorder: 'rgba(15,23,42,0.12)',
  colorText: '#0f172a',
  colorTextSecondary: '#64748b',
  colorTextPlaceholder: '#94a3b8',
  colorLink: '#00a387',
}

const darkComponents = {
  Button: { primaryColor: '#060d1f' },
  Input: { colorBgContainer: 'rgba(255,255,255,0.05)' },
  InputNumber: { colorBgContainer: 'rgba(255,255,255,0.05)' },
  Select: { colorBgContainer: 'rgba(255,255,255,0.05)', colorBgElevated: '#0f2044' },
  DatePicker: { colorBgContainer: 'rgba(255,255,255,0.05)', colorBgElevated: '#0f2044' },
  Form: { labelColor: '#94a3b8', labelFontSize: 12 },
  Collapse: { colorBgContainer: 'rgba(255,255,255,0.02)', headerBg: 'rgba(255,255,255,0.03)' },
  Table: {
    colorBgContainer: 'rgba(255,255,255,0.02)',
    headerBg: 'rgba(255,255,255,0.06)',
    rowHoverBg: 'rgba(0,212,170,0.06)',
  },
  Tag: { colorBgBase: 'transparent' },
}

const lightComponents = {
  Button: { primaryColor: '#0f172a' },
  Input: { colorBgContainer: '#f8fafc' },
  InputNumber: { colorBgContainer: '#f8fafc' },
  Select: { colorBgContainer: '#f8fafc', colorBgElevated: '#ffffff' },
  DatePicker: { colorBgContainer: '#f8fafc', colorBgElevated: '#ffffff' },
  Form: { labelColor: '#64748b', labelFontSize: 12 },
  Collapse: { colorBgContainer: 'rgba(15,23,42,0.02)', headerBg: 'rgba(15,23,42,0.03)' },
  Table: {
    colorBgContainer: '#ffffff',
    headerBg: 'rgba(15,23,42,0.04)',
    rowHoverBg: 'rgba(0,212,170,0.08)',
  },
  Tag: { colorBgBase: 'transparent' },
}

export function buildTheme(mode: 'dark' | 'light'): ThemeConfig {
  if (mode === 'dark') {
    return {
      algorithm: theme.darkAlgorithm,
      token: { ...baseTokens, ...darkTokens },
      components: darkComponents,
    }
  }
  return {
    algorithm: theme.defaultAlgorithm,
    token: { ...baseTokens, ...lightTokens },
    components: lightComponents,
  }
}
