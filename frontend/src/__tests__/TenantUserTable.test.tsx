import { render, screen, waitFor, act, cleanup } from '@testing-library/react'
import { ConfigProvider } from 'antd'
import { TenantUserTable } from '../components/TenantUserTable'

// Mock the api client
jest.mock('../api/client', () => ({
  api: {
    get: jest.fn().mockResolvedValue({
      data: [
        {
          id: 'user-1',
          username: 'jdoe',
          email: 'jdoe@test.com',
          full_name: 'John Doe',
          role: 'underwriter',
          is_active: true,
          is_deleted: false,
          invited_at: '2026-01-15T10:00:00Z',
          must_change_password: false,
          last_login_at: '2026-11-18T08:30:00Z',
          tenant_id: 'test-tenant'
        },
        {
          id: 'user-2',
          username: 'asmith',
          email: 'asmith@test.com',
          full_name: 'Alice Smith',
          role: 'admin',
          is_active: true,
          is_deleted: false,
          invited_at: '2026-02-20T14:00:00Z',
          must_change_password: false,
          last_login_at: '2026-11-19T09:15:00Z',
          tenant_id: 'test-tenant'
        },
        {
          id: 'user-3',
          username: 'pending',
          email: 'pending@test.com',
          full_name: 'Pending User',
          role: 'agent',
          is_active: false,
          is_deleted: false,
          invited_at: '2026-11-19T10:00:00Z',
          must_change_password: true,
          last_login_at: null,
          tenant_id: 'test-tenant'
        }
      ]
    }),
    put: jest.fn().mockResolvedValue({ data: {} }),
    delete: jest.fn().mockResolvedValue({ data: {} }),
    post: jest.fn().mockResolvedValue({ data: {} }),
  }
}))

const renderWithProviders = (component: React.ReactNode) => {
  return render(
    <ConfigProvider>
      {component}
    </ConfigProvider>
  )
}

afterEach(() => {
  cleanup()
})

describe('TenantUserTable', () => {
  test('renders user table with search, filters, and invite button', async () => {
    renderWithProviders(<TenantUserTable />)

    // Wait for loading to complete
    await waitFor(() => {
      expect(screen.queryByText(/Loading/i)).not.toBeInTheDocument()
    })

    // Check for search input
    expect(screen.getByPlaceholderText(/Search by username, name or email/i)).toBeInTheDocument()

    // Check for role filter
    expect(screen.getByText(/All roles/i)).toBeInTheDocument()

    // Check for status filter
    expect(screen.getByText(/All statuses/i)).toBeInTheDocument()

    // Check for refresh button
    expect(screen.getByText(/Refresh/i)).toBeInTheDocument()

    // Check for invite button
    expect(screen.getByText(/Invite User/i)).toBeInTheDocument()

    // Check for user rows - use more specific matchers to avoid email partial matches
    expect(screen.getByText('jdoe')).toBeInTheDocument()
    expect(screen.getByText('asmith')).toBeInTheDocument()
    expect(screen.getByText('pending')).toBeInTheDocument()

    // Check for role badges - use getAllByText since Select options also have these texts
    expect(screen.getAllByText('underwriter').length).toBeGreaterThan(0)
    expect(screen.getAllByText('admin').length).toBeGreaterThan(0)
    expect(screen.getAllByText('agent').length).toBeGreaterThan(0)
  })

  test('opens invite modal when Invite User clicked', async () => {
    renderWithProviders(<TenantUserTable />)

    await waitFor(() => {
      expect(screen.queryByText(/Loading/i)).not.toBeInTheDocument()
    })

    // Click invite button
    const inviteButton = screen.getByText(/Invite User/i)
    await act(async () => {
      inviteButton.click()
    })

    // Check modal opens
    await waitFor(() => {
      expect(screen.getByText(/Invite New User/i)).toBeInTheDocument()
    })

    // Check form fields
    expect(screen.getByLabelText(/Email/i)).toBeInTheDocument()
    expect(screen.getByLabelText(/Role/i)).toBeInTheDocument()
    expect(screen.getByText(/Send Invite/i)).toBeInTheDocument()
  })
})