import { render, screen, waitFor, act, cleanup } from '@testing-library/react'
import { ConfigProvider } from 'antd'
import { TenantAuditLogTable } from '../components/TenantAuditLogTable'

// Mock the api client
jest.mock('../api/client', () => ({
  api: {
    get: jest.fn().mockResolvedValue({
      data: {
        events: [
          {
            event_id: 1,
            tenant_id: 'test-tenant',
            user_id: 'admin',
            action: 'login',
            resource: 'auth',
            resource_id: null,
            category: 'authentication',
            outcome: 'success',
            metadata: { ip: '192.168.1.1' },
            ip_address: '192.168.1.1',
            user_agent: 'Mozilla/5.0',
            created_at: '2026-11-18T10:00:00Z',
          },
          {
            event_id: 2,
            tenant_id: 'test-tenant',
            user_id: 'user1',
            action: 'update_branding',
            resource: 'tenant_branding',
            resource_id: 'branding-1',
            category: 'configuration',
            outcome: 'success',
            metadata: { fields: ['primary_color'] },
            ip_address: '192.168.1.2',
            user_agent: 'Mozilla/5.0',
            created_at: '2026-11-18T11:30:00Z',
          },
          {
            event_id: 3,
            tenant_id: 'test-tenant',
            user_id: 'user2',
            action: 'create_api_key',
            resource: 'api_key',
            resource_id: 'key-1',
            category: 'api',
            outcome: 'failure',
            metadata: { error: 'Invalid scopes' },
            ip_address: '192.168.1.3',
            user_agent: 'Mozilla/5.0',
            created_at: '2026-11-18T12:00:00Z',
          },
        ],
        total: 3,
        page: 1,
        page_size: 50,
      }
    }),
  }
}))

const renderWithProviders = (component: React.ReactNode) => {
  return render(
    <ConfigProvider>
      {component}
    </ConfigProvider>
  )
}

describe('TenantAuditLogTable', () => {
  beforeEach(() => {
    cleanup()
  })

  test('renders audit log table with filters and export button', async () => {
    renderWithProviders(<TenantAuditLogTable />)

    // Wait for loading to complete
    await waitFor(() => {
      expect(screen.queryByText(/Loading/i)).not.toBeInTheDocument()
    })

    // Check for filter form
    // Check for search input
    expect(screen.getByPlaceholderText(/Search action/i)).toBeInTheDocument()

    // Check for buttons
    expect(screen.getByText(/Filter/i)).toBeInTheDocument()
    expect(screen.getByText(/Reset/i)).toBeInTheDocument()
    expect(screen.getByText(/Export CSV/i)).toBeInTheDocument()

    // Check for event rows
    expect(screen.getByText(/login/i)).toBeInTheDocument()
    expect(screen.getByText(/update_branding/i)).toBeInTheDocument()
    expect(screen.getByText(/create_api_key/i)).toBeInTheDocument()

    // Check for categories
    expect(screen.getByText(/authentication/i)).toBeInTheDocument()
    expect(screen.getByText(/configuration/i)).toBeInTheDocument()
    expect(screen.getAllByText(/api/i).length).toBeGreaterThan(0)

    // Check for outcomes
    expect(screen.getAllByText(/success/i).length).toBeGreaterThan(0)
    expect(screen.getAllByText(/failure/i).length).toBeGreaterThan(0)

    // Check for pagination
    expect(screen.getByText(/of 3/i)).toBeInTheDocument()
  })

  test('shows resource ID and IP address', async () => {
    renderWithProviders(<TenantAuditLogTable />)

    await waitFor(() => {
      expect(screen.queryByText(/Loading/i)).not.toBeInTheDocument()
    })

    // Check for resource IDs
    expect(screen.getByText(/branding-1/i)).toBeInTheDocument()
    expect(screen.getByText(/key-1/i)).toBeInTheDocument()

    // Check for IP addresses
    expect(screen.getByText(/192.168.1.1/i)).toBeInTheDocument()
    expect(screen.getByText(/192.168.1.2/i)).toBeInTheDocument()
    expect(screen.getByText(/192.168.1.3/i)).toBeInTheDocument()
  })
})