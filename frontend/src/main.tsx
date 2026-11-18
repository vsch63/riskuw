import React from 'react'
import ReactDOM from 'react-dom/client'
import { ConfigProvider } from 'antd'
import App from './App'
import { ThemeModeProvider, useThemeMode } from './context/ThemeModeProvider'
import { FeatureFlagProvider } from './context/FeatureFlagContext'
import { buildTheme } from './theme'
import './styles/globals.css'

function ThemedApp() {
  const { mode } = useThemeMode()
  return (
    <ConfigProvider theme={buildTheme(mode)}>
      <App />
    </ConfigProvider>
  )
}

ReactDOM.createRoot(document.getElementById('root')!).render(
  <React.StrictMode>
    <ThemeModeProvider>
      <FeatureFlagProvider>
        <ThemedApp />
      </FeatureFlagProvider>
    </ThemeModeProvider>
  </React.StrictMode>,
)
