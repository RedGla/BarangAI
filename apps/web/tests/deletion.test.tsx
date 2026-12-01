import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import App from '../src/app/App'

const pending = { status: 'pending', reason: 'My house is in the photo.', note: null }

function serve(role: string, calls: Array<{ url: string; init?: RequestInit }>) {
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input)
      calls.push({ url, init })
      if (url.endsWith('/auth/me'))
        return Response.json({ id: 's1', email: 'staff@example.test', role, barangay: 'San Jose' })
      if (url.endsWith('/reports/rep1/deletion-request/decision')) return Response.json({ status: 'approved' })
      if (url.endsWith('/reports/rep1/duplicates'))
        return Response.json({ embedding_available: false, suggestions: [], manual_review_required: true })
      if (url.endsWith('/reports/rep1'))
        return Response.json({
          id: 'rep1',
          status: 'Pending',
          resident_category: 'flooding',
          events: [],
          deletion_request: pending,
        })
      if (url.endsWith('/reports'))
        return Response.json([{ id: 'rep1', status: 'Pending', resident_category: 'flooding' }])
      return Response.json([])
    }),
  )
}

afterEach(() => {
  cleanup()
  window.history.replaceState(null, '', '/')
  vi.unstubAllGlobals()
})

describe('deletion requests', () => {
  it('lets barangay staff approve a resident request, with no admin-only delete panel', async () => {
    const calls: Array<{ url: string; init?: RequestInit }> = []
    serve('staff', calls)
    window.history.replaceState(null, '', '/desk/reports/rep1')
    render(<App />)
    expect(await screen.findByText('My house is in the photo.')).toBeInTheDocument()
    expect(screen.queryByText('Delete this report')).not.toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Approve and delete' }))
    await waitFor(() => {
      const decision = calls.find(call => call.url.endsWith('/deletion-request/decision'))
      expect(JSON.parse(String(decision?.init?.body))).toEqual({ decision: 'approved' })
    })
  })
})
