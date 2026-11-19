import { render, screen, waitFor } from '@testing-library/react'
import { ConfigProvider } from 'antd'
import { TenantBrandingForm } from '../components/TenantBrandingForm'

// Mock the api client
jest.mock('../api/client', () => ({
  api: {
    get: jest.fn().mockResolvedValue({
      data: {
        primary_color: '#00d4aa',
        secondary_color: '#0f172a',
        company_name: 'Test Corp',
        support_email: 'support@test.com',
        logo_url: '',
        favicon_url: ''
      }
    }),
    put: jest.fn().mockResolvedValue({ data: {} }),
  }
}))

const renderWithProviders = (component: React.ReactNode) => {
  return render(
    <ConfigProvider>
      {component}
    </ConfigProvider>
  )
}

describe('TenantBrandingForm', () => {
  test('renders color pickers, logo upload, and preview', async () => {
    renderWithProviders(<TenantBrandingForm />)

    // Wait for loading to complete
    await waitFor(() => {
      expect(screen.queryByText(/Loading/i)).not.toBeInTheDocument()
    })

    // Check for color pickers - use getByText for label text since ColorPicker uses div
    expect(screen.getByText(/Primary Color/i)).toBeInTheDocument()
    expect(screen.getByText(/Secondary Color/i)).toBeInTheDocument()

    // Check for logo upload
    expect(screen.getByText(/Upload Logo/i)).toBeInTheDocument()

    // Check for company name input
    expect(screen.getByLabelText(/Company Name/i)).toBeInTheDocument()

    // Check for preview section
    expect(screen.getByText(/Live Preview/i)).toBeInTheDocument()

    // Check for save button
    expect(screen.getByText(/Save Branding/i)).toBeInTheDocument()
  })
})