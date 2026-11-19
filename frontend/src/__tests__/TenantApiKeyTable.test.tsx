import { render, screen, waitFor, act, cleanup } from '@testing-library/react'
import { ConfigProvider } from 'antd'
import { TenantApiKeyTable } from '../components/TenantApiKeyTable'

// Mock the api client
jest.mock('../api/client', () => ({
  api: {
    get: jest.fn().mockResolvedValue({
      data: [
        {
          id: 'key-1',
          name: 'Production Key',
          key_prefix: 'rk_live_abc123',
          scopes: ['products:read', 'products:write', 'evaluations:read'],
          expires_at: '2027-01-15T10:00:00Z',
          last_used_at: '2026-11-18T08:30:00Z',
          revoked_at: null,
          created_at: '2026-01-15T10:00:00Z',
          created_by: 'admin',
        },
        {
          id: 'key-2',
          name: 'Test Key',
          key_prefix: 'rk_live_def456',
          scopes: ['products:read'],
          expires_at: null,
          last_used_at: null,
          revoked_at: '2026-10-01T12:00:00Z',
          created_at: '2026-02-20T14:00:00Z',
          created_by: 'admin',
        },
      ]
    }),
    post: jest.fn().mockResolvedValue({
      data: {
        api_key: 'rk_live_abc123def456ghi789jkl012mnop345',
        key: {
          id: 'key-3',
          name: 'New Key',
          key_prefix: 'rk_live_new789',
          scopes: ['products:read'],
          expires_at: null,
          last_used_at: null,
          revoked_at: null,
          created_at: '2026-11-19T10:00:00Z',
          created_by: 'admin',
        }
      }
    }),
    delete: jest.fn().mockResolvedValue({ data: {} }),
  }
}))

const renderWithProviders = (component: React.ReactNode) => {
  return render(
    <ConfigProvider>
      {component}
    </ConfigProvider>
  )
}

describe('TenantApiKeyTable', () => {
  beforeEach(() => {
    cleanup()
  })

  test('renders API keys table with create button', async () => {
    renderWithProviders(<TenantApiKeyTable />)

    // Wait for loading to complete
    await waitFor(() => {
      expect(screen.queryByText(/Loading/i)).not.toBeInTheDocument()
    })

    // Check for refresh button
    expect(screen.getByText(/Refresh/i)).toBeInTheDocument()

    // Check for create button
    expect(screen.getByText(/Create API Key/i)).toBeInTheDocument()

    // Check for key rows
    expect(screen.getByText(/Production Key/i)).toBeInTheDocument()
    expect(screen.getByText(/Test Key/i)).toBeInTheDocument()

    // Check for key prefix (masked)
    expect(screen.getByText(/rk_live_abc123/i)).toBeInTheDocument()
    expect(screen.getByText(/rk_live_def456/i)).toBeInTheDocument()

    // Check for scopes (they appear in table and in modal options)
    expect(screen.getAllByText(/products:read/i).length).toBeGreaterThan(0)
    expect(screen.getAllByText(/products:write/i).length).toBeGreaterThan(0)
    expect(screen.getAllByText(/evaluations:read/i).length).toBeGreaterThan(0)

    // Check for status badges
    expect(screen.getByText(/Active/i)).toBeInTheDocument()
    expect(screen.getByText(/Revoked/i)).toBeInTheDocument()
  })

  test('opens create modal and shows secret once', async () => {
    renderWithProviders(<TenantApiKeyTable />)

    await waitFor(() => {
      expect(screen.queryByText(/Loading/i)).not.toBeInTheDocument()
    })

    // Click create button (the button, not the modal title)
    const createButton = screen.getByRole('button', { name: /Create API Key/i })
    await act(async () => {
      createButton.click()
    })

    // Check modal opens - look for modal title
    await waitFor(() => {
      expect(screen.getByRole('dialog')).toBeInTheDocument()
    })

    // Check form fields
    expect(screen.getByLabelText(/Key Name/i)).toBeInTheDocument()
    expect(screen.getByLabelText(/Scopes/i)).toBeInTheDocument()
    expect(screen.getByLabelText(/Expires In/i)).toBeInTheDocument()

    // Check warning about secret shown once
    expect(screen.getByText(/ONLY ONCE after creation/i)).toBeInTheDocument()
  })
})