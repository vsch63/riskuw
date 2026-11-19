import { render, screen, waitFor, act } from '@testing-library/react'
import { ConfigProvider } from 'antd'
import { ProductVersionList } from '../components/ProductVersionList'
import { api } from '../api/client'

// Mock the api client
jest.mock('../api/client', () => {
  const mockVersionsResponse = [
    {
      id: 'ver-3',
      version_number: 3,
      product_code: 'IND-TERM-20',
      created_at: '2026-11-18T10:00:00Z',
      changed_by: 'admin',
      change_reason: 'Updated thresholds for Q4',
    },
    {
      id: 'ver-2',
      version_number: 2,
      product_code: 'IND-TERM-20',
      created_at: '2026-06-15T10:00:00Z',
      changed_by: 'admin',
      change_reason: 'Annual review',
    },
    {
      id: 'ver-1',
      version_number: 1,
      product_code: 'IND-TERM-20',
      created_at: '2026-01-15T10:00:00Z',
      changed_by: 'admin',
      change_reason: 'Initial version',
    },
  ]

  const mockDiffResponse = {
    data: {
      from_version: 1,
      to_version: 2,
      total_changes: 3,
      changes: [
        { field: 'product.stp_threshold', old_value: 50, new_value: 60, change_type: 'changed' },
        { field: 'product.max_age', old_value: 65, new_value: 70, change_type: 'changed' },
        { field: 'rules[0].is_enabled', old_value: true, new_value: false, change_type: 'changed' },
      ]
    }
  }

  const mockRollbackResponse = {
    data: {
      version_number: 4,
      rollback_from_version: 1,
      message: 'Product rolled back to version 1, created new version 4'
    }
  }

  const mockVersionDetailResponse = {
    data: {
      id: 'ver-1',
      version_number: 1,
      product_code: 'IND-TERM-20',
      created_at: '2026-01-15T10:00:00Z',
      changed_by: 'admin',
      change_reason: 'Initial version',
      snapshot: {
        product: { product_code: 'IND-TERM-20', stp_threshold: 50 },
        rules: [{ rule_id: 'RULE-001', is_enabled: true }],
        thresholds: [{ stp_threshold: 50, refer_threshold: 150, decline_threshold: 300 }],
        build_table: [],
        formulas: [],
        uw_scales: [],
      }
    }
  }

  return {
    api: {
      get: jest.fn().mockImplementation((url: string) => {
        if (url.includes('/versions/diff')) {
          return Promise.resolve(mockDiffResponse)
        }
        if (url.match(/\/versions\/\d+$/)) {
          // Single version detail
          return Promise.resolve(mockVersionDetailResponse)
        }
        // List versions
        return Promise.resolve({ data: mockVersionsResponse })
      }),
      post: jest.fn().mockResolvedValue(mockRollbackResponse),
    }
  }
})

const renderWithProviders = (component: React.ReactNode) => {
  return render(
    <ConfigProvider>
      {component}
    </ConfigProvider>
  )
}

describe('ProductVersionList', () => {
  test('renders version list table with Version, Date, Author, Reason, Actions columns', async () => {
    renderWithProviders(<ProductVersionList productCode="IND-TERM-20" />)

    // Wait for loading to complete
    await waitFor(() => {
      expect(screen.queryByText(/Loading/i)).not.toBeInTheDocument()
    })

    // Check for column headers - use getByRole for table headers to be more specific
    expect(screen.getByRole('columnheader', { name: /Version/i })).toBeInTheDocument()
    expect(screen.getByRole('columnheader', { name: /Date/i })).toBeInTheDocument()
    expect(screen.getByRole('columnheader', { name: /Author/i })).toBeInTheDocument()
    expect(screen.getByRole('columnheader', { name: /Reason/i })).toBeInTheDocument()
    expect(screen.getByRole('columnheader', { name: /Actions/i })).toBeInTheDocument()

    // Check for version rows (should show 3 versions)
    expect(screen.getByText('v3')).toBeInTheDocument()
    expect(screen.getByText('v2')).toBeInTheDocument()
    expect(screen.getByText('v1')).toBeInTheDocument()

    // Check for authors - there are 3 rows with 'admin'
    const authors = screen.getAllByText('admin')
    expect(authors.length).toBe(3)

    // Check for reasons
    expect(screen.getByText('Updated thresholds for Q4')).toBeInTheDocument()
    expect(screen.getByText('Annual review')).toBeInTheDocument()
    expect(screen.getByText('Initial version')).toBeInTheDocument()
  })

  test('shows diff modal when View Diff is clicked', async () => {
    renderWithProviders(<ProductVersionList productCode="IND-TERM-20" />)

    await waitFor(() => {
      expect(screen.queryByText(/Loading/i)).not.toBeInTheDocument()
    })

    // Click View Diff button for version 2 (comparing with v1) - button has "Diff" text
    const diffButtons = screen.getAllByRole('button', { name: /Diff/i })
    expect(diffButtons.length).toBeGreaterThan(0)

    await act(async () => {
      diffButtons[1].click() // Click diff for v2 (second button, comparing v2 vs v1)
    })

    // Check modal opens
    await waitFor(() => {
      expect(screen.getByRole('dialog')).toBeInTheDocument()
    })

    // Check diff content
    expect(screen.getByText(/Diff: v1 → v2/i)).toBeInTheDocument()
    expect(screen.getByText(/product.stp_threshold/i)).toBeInTheDocument()
    expect(screen.getByText(/product.max_age/i)).toBeInTheDocument()
    expect(screen.getByText(/rules\[0\].is_enabled/i)).toBeInTheDocument()
  })

  test('shows rollback confirmation when Rollback is clicked', async () => {
    renderWithProviders(<ProductVersionList productCode="IND-TERM-20" />)

    await waitFor(() => {
      expect(screen.queryByText(/Loading/i)).not.toBeInTheDocument()
    })

    // Click Rollback button for version 1 (third row) - button has "Rollback" text
    const rollbackButtons = screen.getAllByRole('button', { name: /Rollback/i })
    expect(rollbackButtons.length).toBeGreaterThan(0)

    await act(async () => {
      rollbackButtons[2].click() // Click rollback for v1 (third button)
    })

    // Check rollback confirmation modal opens
    await waitFor(() => {
      expect(screen.getByRole('dialog')).toBeInTheDocument()
    })

    // Check modal content - title includes version number
    expect(screen.getByText(/Rollback to version 1/i)).toBeInTheDocument()
    expect(screen.getByLabelText(/Reason for rollback/i)).toBeInTheDocument()
    expect(screen.getByText(/Confirm Rollback/i)).toBeInTheDocument()
    expect(screen.getByText(/Cancel/i)).toBeInTheDocument()
  })

  test('shows empty state when no versions exist', async () => {
    // Override mock for this test
    ;(api.get as jest.Mock).mockResolvedValueOnce({ data: [] })

    renderWithProviders(<ProductVersionList productCode="NEW-PRODUCT" />)

    await waitFor(() => {
      expect(screen.queryByText(/Loading/i)).not.toBeInTheDocument()
    })

    expect(screen.getByText(/No versions found/i)).toBeInTheDocument()
    expect(screen.getByText(/Create a version by updating the product/i)).toBeInTheDocument()
  })
})