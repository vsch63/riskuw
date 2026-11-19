import { render, screen } from '@testing-library/react'
import { BrowserRouter } from 'react-router-dom'
import { ConfigProvider } from 'antd'
import { TenantAdminPage } from '../pages/TenantAdminPage'

// Mock the auth store
jest.mock('../context/authStore', () => ({
  useAuthStore: () => ({
    user: {
      username: 'admin',
      role: 'admin',
      tenant_id: '00000000-0000-0000-0000-000000000001',
      token: 'test-token'
    }
  })
}))

// Mock the api client
jest.mock('../api/client', () => ({
  api: {
    get: jest.fn().mockResolvedValue({ data: {} })
  }
}))

const renderWithProviders = (component: React.ReactNode) => {
  return render(
    <ConfigProvider>
      <BrowserRouter>
        {component}
      </BrowserRouter>
    </ConfigProvider>
  )
}

describe('TenantAdminPage', () => {
  test('renders 4 tabs: Branding, Users, API Keys, Audit Log', () => {
    renderWithProviders(<TenantAdminPage />)
    // Use getByText with regex to match tab labels (Ant Design renders them in various ways)
    expect(screen.getByText(/Branding/i)).toBeInTheDocument()
    expect(screen.getByText(/Users/i)).toBeInTheDocument()
    expect(screen.getByText(/API Keys/i)).toBeInTheDocument()
    expect(screen.getByText(/Audit Log/i)).toBeInTheDocument()
  })
})