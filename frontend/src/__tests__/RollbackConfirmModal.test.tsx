import { render, screen, waitFor, act } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { ConfigProvider } from 'antd'
import { RollbackConfirmModal } from '../components/RollbackConfirmModal'

const mockVersion = {
  id: 'ver-1',
  version_number: 1,
  product_code: 'IND-TERM-20',
  created_at: '2026-01-15T10:00:00Z',
  changed_by: 'admin',
  change_reason: 'Initial version',
  deleted_at: undefined,
}

const mockDiffData = {
  from_version: 1,
  to_version: 2,
  total_changes: 2,
  changes: [
    { field: 'product.stp_threshold', old_value: 50, new_value: 60, change_type: 'changed' as const },
    { field: 'product.max_age', old_value: 65, new_value: 70, change_type: 'changed' as const },
  ]
}

const renderWithProviders = (component: React.ReactNode) => {
  return render(
    <ConfigProvider>
      {component}
    </ConfigProvider>
  )
}

describe('RollbackConfirmModal', () => {
  test('renders modal with version info when open', async () => {
    renderWithProviders(
      <RollbackConfirmModal
        open={true}
        onCancel={jest.fn()}
        onConfirm={jest.fn()}
        selectedVersion={mockVersion}
        diffData={mockDiffData}
      />
    )

    await waitFor(() => {
      expect(screen.getByRole('dialog')).toBeInTheDocument()
    })

    expect(screen.getByText('Rollback to version 1')).toBeInTheDocument()
    expect(screen.getByText('Initial version')).toBeInTheDocument()
    expect(screen.getByText('admin')).toBeInTheDocument()
  })

  test('shows diff preview when diffData provided', async () => {
    renderWithProviders(
      <RollbackConfirmModal
        open={true}
        onCancel={jest.fn()}
        onConfirm={jest.fn()}
        selectedVersion={mockVersion}
        diffData={mockDiffData}
      />
    )

    await waitFor(() => {
      expect(screen.getByText('product.stp_threshold')).toBeInTheDocument()
      expect(screen.getByText('product.max_age')).toBeInTheDocument()
      expect(screen.getByText('50')).toBeInTheDocument()
      expect(screen.getByText('60')).toBeInTheDocument()
    })
  })

  test('renders reason input field', async () => {
    renderWithProviders(
      <RollbackConfirmModal
        open={true}
        onCancel={jest.fn()}
        onConfirm={jest.fn()}
        selectedVersion={mockVersion}
        diffData={mockDiffData}
      />
    )

    await waitFor(() => {
      expect(screen.getByLabelText(/Reason for rollback/i)).toBeInTheDocument()
    })
  })

  test('calls onConfirm with reason when form submitted', async () => {
    const onConfirm = jest.fn()
    const onCancel = jest.fn()

    renderWithProviders(
      <RollbackConfirmModal
        open={true}
        onCancel={onCancel}
        onConfirm={onConfirm}
        selectedVersion={mockVersion}
        diffData={mockDiffData}
      />
    )

    await waitFor(() => {
      expect(screen.getByLabelText(/Reason for rollback/i)).toBeInTheDocument()
    })

    // Fill in reason using userEvent
    const textArea = screen.getByLabelText(/Reason for rollback/i)
    await userEvent.type(textArea, 'Reverting threshold changes')

    // Click confirm using userEvent
    const confirmButton = screen.getByText('Confirm Rollback')
    await userEvent.click(confirmButton)

    expect(onConfirm).toHaveBeenCalledWith('Reverting threshold changes')
  })

  test('calls onCancel when cancel button clicked', async () => {
    const onConfirm = jest.fn()
    const onCancel = jest.fn()

    renderWithProviders(
      <RollbackConfirmModal
        open={true}
        onCancel={onCancel}
        onConfirm={onConfirm}
        selectedVersion={mockVersion}
        diffData={mockDiffData}
      />
    )

    await waitFor(() => {
      expect(screen.getByText('Cancel')).toBeInTheDocument()
    })

    const cancelButton = screen.getByText('Cancel')
    await act(async () => {
      cancelButton.click()
    })

    expect(onCancel).toHaveBeenCalled()
  })

  test('does not render when open is false', () => {
    renderWithProviders(
      <RollbackConfirmModal
        open={false}
        onCancel={jest.fn()}
        onConfirm={jest.fn()}
        selectedVersion={mockVersion}
        diffData={mockDiffData}
      />
    )

    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
  })

  test('shows loading state on confirm button', async () => {
    renderWithProviders(
      <RollbackConfirmModal
        open={true}
        onCancel={jest.fn()}
        onConfirm={jest.fn()}
        selectedVersion={mockVersion}
        diffData={mockDiffData}
        loading={true}
      />
    )

    await waitFor(() => {
      const confirmButton = screen.getByText('Confirm Rollback')
      // Ant Design Button adds 'loading' class when loading prop is true
      const buttonElement = confirmButton.closest('button')
      expect(buttonElement).toHaveClass('ant-btn-loading')
    })
  })
})