import { render, screen, waitFor } from '@testing-library/react'
import { ConfigProvider } from 'antd'
import { ProductVersionDiff } from '../components/ProductVersionDiff'

const renderWithProviders = (component: React.ReactNode) => {
  return render(
    <ConfigProvider>
      {component}
    </ConfigProvider>
  )
}

describe('ProductVersionDiff', () => {
  const mockDiffData = {
    from_version: 1,
    to_version: 2,
    total_changes: 3,
    changes: [
      { field: 'product.stp_threshold', old_value: 50, new_value: 60, change_type: 'changed' as const },
      { field: 'product.max_age', old_value: 65, new_value: 70, change_type: 'changed' as const },
      { field: 'rules[0].is_enabled', old_value: true, new_value: false, change_type: 'changed' as const },
    ]
  }

  test('renders diff table with changes', async () => {
    renderWithProviders(<ProductVersionDiff diffData={mockDiffData} />)

    await waitFor(() => {
      expect(screen.getByText('product.stp_threshold')).toBeInTheDocument()
      expect(screen.getByText('product.max_age')).toBeInTheDocument()
      expect(screen.getByText('rules[0].is_enabled')).toBeInTheDocument()
    })

    // Check old and new values
    expect(screen.getByText('50')).toBeInTheDocument()
    expect(screen.getByText('60')).toBeInTheDocument()
    expect(screen.getByText('65')).toBeInTheDocument()
    expect(screen.getByText('70')).toBeInTheDocument()
    expect(screen.getByText('true')).toBeInTheDocument()
    expect(screen.getByText('false')).toBeInTheDocument()

    // Check change type badges
    const changedTags = screen.getAllByText('changed')
    expect(changedTags.length).toBe(3)

    // Check total changes - text is split by <strong> tag, verify both parts exist
    expect(screen.getByText('Total changes:')).toBeInTheDocument()
    expect(screen.getByText('3')).toBeInTheDocument()
  })

  test('shows empty state when no changes', async () => {
    const emptyDiff = {
      from_version: 1,
      to_version: 2,
      total_changes: 0,
      changes: []
    }
    renderWithProviders(<ProductVersionDiff diffData={emptyDiff} />)

    await waitFor(() => {
      expect(screen.getByText('No changes between these versions.')).toBeInTheDocument()
    })
  })

  test('shows loading spinner when loading', async () => {
    renderWithProviders(<ProductVersionDiff diffData={null} loading={true} />)

    await waitFor(() => {
      // Ant Design Spin renders a div with aria-busy="true" and class "ant-spin"
      const spinElement = screen.getByTestId('loading-spin')
      expect(spinElement).toBeInTheDocument()
    })
  })

  test('shows added and removed change types correctly', async () => {
    const diffWithAddedRemoved = {
      from_version: 1,
      to_version: 2,
      total_changes: 2,
      changes: [
        { field: 'product.new_field', old_value: null, new_value: 'added value', change_type: 'added' as const },
        { field: 'product.old_field', old_value: 'removed value', new_value: null, change_type: 'removed' as const },
      ]
    }
    renderWithProviders(<ProductVersionDiff diffData={diffWithAddedRemoved} />)

    await waitFor(() => {
      expect(screen.getByText('product.new_field')).toBeInTheDocument()
      expect(screen.getByText('product.old_field')).toBeInTheDocument()

      // Added shows — for old value (two occurrences - one for each row)
      const dashes = screen.getAllByText('—')
      expect(dashes.length).toBeGreaterThanOrEqual(2)

      // Check badges
      const addedTag = screen.getByText('added')
      const removedTag = screen.getByText('removed')
      expect(addedTag).toBeInTheDocument()
      expect(removedTag).toBeInTheDocument()
    })
  })
})