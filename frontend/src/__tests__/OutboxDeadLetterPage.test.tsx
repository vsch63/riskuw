import { render, screen, waitFor, act } from '@testing-library/react'
import { ConfigProvider } from 'antd'

// Mock the outboxAPI BEFORE importing the component
jest.mock('../api/client', () => {
  const mockDeadLetters = [
    {
      id: 'dl-1',
      tenant_id: 'tenant-1',
      aggregate_type: 'policy',
      aggregate_id: 'pol-123',
      event_type: 'policy.created',
      payload: { policy_number: 'POL-001', amount: 100000 },
      idempotency_key: 'policy:created:pol-123',
      status: 'dead_letter',
      retry_count: 5,
      next_retry_at: null,
      last_error: 'Connection timeout to downstream service',
      created_at: '2026-11-20T10:00:00Z',
      processed_at: null,
    },
    {
      id: 'dl-2',
      tenant_id: 'tenant-1',
      aggregate_type: 'case',
      aggregate_id: 'case-456',
      event_type: 'case.referred',
      payload: { case_id: 'case-456', reason: 'Medical review required' },
      idempotency_key: 'case:referred:case-456',
      status: 'dead_letter',
      retry_count: 3,
      next_retry_at: null,
      last_error: 'HTTP 500 from notification service',
      created_at: '2026-11-20T11:00:00Z',
      processed_at: null,
    },
  ]

  return {
    outboxAPI: {
      getDeadLetters: jest.fn().mockResolvedValue({
        data: { dead_letters: mockDeadLetters, total: 2, page: 1, page_size: 50 }
      }),
      retryDeadLetter: jest.fn().mockResolvedValue({ status: 'retry_queued' }),
    }
  }
})

// Import after mock is set up
import { OutboxDeadLetterPage } from '../pages/OutboxDeadLetterPage'

const renderWithProviders = (component: React.ReactNode) => {
  return render(<ConfigProvider>{component}</ConfigProvider>)
}

describe('OutboxDeadLetterPage', () => {
  test('renders dead letter table with columns', async () => {
    renderWithProviders(<OutboxDeadLetterPage />)

    // Wait for loading to complete
    await waitFor(() => {
      expect(screen.queryByText(/Loading/i)).not.toBeInTheDocument()
    })

    await waitFor(() => {
      expect(screen.getByText('Event Type')).toBeInTheDocument()
      expect(screen.getByText('Aggregate')).toBeInTheDocument()
      expect(screen.getByText('Retry Count')).toBeInTheDocument()
      expect(screen.getByText('Last Error')).toBeInTheDocument()
      expect(screen.getByText('Actions')).toBeInTheDocument()
    })
  })

  test('renders dead letter rows with correct data', async () => {
    renderWithProviders(<OutboxDeadLetterPage />)

    // Wait for loading to complete
    await waitFor(() => {
      expect(screen.queryByText(/Loading/i)).not.toBeInTheDocument()
    })

    await waitFor(() => {
      expect(screen.getByText('policy.created')).toBeInTheDocument()
      expect(screen.getByText('case.referred')).toBeInTheDocument()
    })
  })

  test('shows View button for payload', async () => {
    renderWithProviders(<OutboxDeadLetterPage />)

    await waitFor(() => {
      expect(screen.queryByText(/Loading/i)).not.toBeInTheDocument()
    })

    await waitFor(() => {
      const viewButtons = screen.getAllByRole('button', { name: /View/i })
      expect(viewButtons.length).toBe(2)
    })
  })

  test('shows Retry button for each row', async () => {
    renderWithProviders(<OutboxDeadLetterPage />)

    await waitFor(() => {
      expect(screen.queryByText(/Loading/i)).not.toBeInTheDocument()
    })

    await waitFor(() => {
      const retryButtons = screen.getAllByRole('button', { name: /Retry/i })
      expect(retryButtons.length).toBe(2)
    })
  })

  test('clicking Retry calls retryDeadLetter', async () => {
    renderWithProviders(<OutboxDeadLetterPage />)

    await waitFor(() => {
      expect(screen.queryByText(/Loading/i)).not.toBeInTheDocument()
    })

    await waitFor(() => {
      expect(screen.getByText('policy.created')).toBeInTheDocument()
    })

    const retryButtons = screen.getAllByRole('button', { name: /Retry/i })
    await act(async () => {
      retryButtons[0].click()
    })

    // Verify the API was called
    const { outboxAPI } = await import('../api/client')
    expect(outboxAPI.retryDeadLetter).toHaveBeenCalledWith('dl-1')
  })
})