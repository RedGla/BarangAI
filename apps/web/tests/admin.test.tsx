import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import App from '../src/app/App'

const ana = {
  id: 'r1',
  email: 'ana@example.test',
  role: 'resident',
  barangay_id: null,
  barangay: null,
  google: false,
  banned: false,
  reports: 2,
}

function serve(role: string, calls: Array<{ url: string; init?: RequestInit }> = []) {
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input)
      calls.push({ url, init })
      if (url.endsWith('/auth/me'))
        return Response.json({ id: 'u1', email: 'admin@example.test', role, barangay: null })
      if (url.endsWith('/rewards/barangays')) return Response.json([{ id: 'b1', name: 'San Jose' }])
      if (url.includes('/admin/accounts?role=resident')) return Response.json([ana])
      if (url.includes('/admin/accounts?role=administrator'))
        return Response.json([{ ...ana, id: 'u1', email: 'admin@example.test', role: 'administrator', reports: 0 }])
      if (url.endsWith('/auth/password')) return new Response(null, { status: 204 })
      if (url.endsWith('/admin/accounts/import')) {
        const apply = (init?.body as FormData).get('apply') === 'true'
        const rows = [{ row: 2, email: 'kim@example.test', role: 'staff', barangay: 'San Jose', error: null }]
        const created = [
          { email: 'kim@example.test', role: 'staff', barangay: 'San Jose', password: 'Abcdefgh23456789' },
        ]
        return Response.json({ rows, created: apply ? created : [] })
      }
      if (url.endsWith('/admin/accounts') && init?.method === 'POST')
        return Response.json({ ...ana, id: 's1', email: 'new@example.test', role: 'staff' }, { status: 201 })
      if (url.endsWith('/admin/accounts/r1/ban')) return Response.json({ ...ana, banned: true })
      if (url.endsWith('/admin/accounts/r1') && init?.method === 'DELETE') return new Response(null, { status: 204 })
      return Response.json([])
    }),
  )
  return calls
}

afterEach(() => {
  cleanup()
  window.history.replaceState(null, '', '/')
  vi.unstubAllGlobals()
})

describe('administrator accounts page', () => {
  it('adds a staff account in a barangay', async () => {
    const calls = serve('administrator')
    window.history.replaceState(null, '', '/desk/accounts')
    render(<App />)
    fireEvent.change(await screen.findByLabelText('Email'), { target: { value: 'new@example.test' } })
    fireEvent.click(screen.getByRole('button', { name: 'Generate' }))
    fireEvent.click(screen.getAllByLabelText('Barangay')[0])
    fireEvent.click(await screen.findByRole('option', { name: 'San Jose' }))
    fireEvent.submit(screen.getByRole('button', { name: 'Add account' }).closest('form')!)
    await waitFor(() =>
      expect(calls.map(c => (c.init?.method ?? 'GET') + ' ' + c.url)).toContain('POST /api/admin/accounts'),
    )
    expect(await screen.findByText(/Account added. They can sign in now./)).toBeInTheDocument()
    const created = calls.find(call => call.url.endsWith('/admin/accounts') && call.init?.method === 'POST')
    const body = JSON.parse(String(created?.init?.body))
    expect(body).toMatchObject({ email: 'new@example.test', role: 'staff', barangay_id: 'b1' })
    expect(body.password).toHaveLength(16)
  })

  it('bans a resident and deletes them only after confirming', async () => {
    const calls = serve('administrator')
    window.history.replaceState(null, '', '/desk/accounts')
    render(<App />)
    fireEvent.click(await screen.findByRole('button', { name: 'Manage' }))
    fireEvent.click(screen.getByRole('button', { name: 'Ban' }))
    await waitFor(() => expect(calls.some(call => call.url.endsWith('/admin/accounts/r1/ban'))).toBe(true))
    fireEvent.click(screen.getByRole('button', { name: 'Delete account' }))
    expect(calls.some(call => call.init?.method === 'DELETE')).toBe(false)
    fireEvent.click(screen.getByRole('button', { name: 'Delete permanently' }))
    await waitFor(() => expect(calls.some(call => call.init?.method === 'DELETE')).toBe(true))
  })

  it("offers only a password change on the administrator's own row", async () => {
    const calls = serve('administrator')
    window.history.replaceState(null, '', '/desk/accounts')
    render(<App />)
    fireEvent.click(await screen.findByRole('tab', { name: 'Admins' }))
    expect(await screen.findByText('You')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Manage' }))
    expect(screen.queryByRole('button', { name: 'Ban' })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Delete account' })).not.toBeInTheDocument()
    fireEvent.change(screen.getByLabelText('Current password'), { target: { value: 'old-password-123' } })
    fireEvent.change(screen.getByLabelText('New password'), { target: { value: 'new-password-456' } })
    fireEvent.submit(screen.getByRole('button', { name: 'Change password' }).closest('form')!)
    await waitFor(() => expect(calls.some(call => call.url.endsWith('/auth/password'))).toBe(true))
    expect(calls.some(call => call.url.includes('/admin/accounts/u1'))).toBe(false)
  })

  it('previews a filled template, then shows each new password once', async () => {
    const calls = serve('administrator')
    window.history.replaceState(null, '', '/desk/accounts')
    render(<App />)
    expect(await screen.findByRole('link', { name: 'Download template' })).toHaveAttribute(
      'href',
      '/api/admin/accounts/import/template',
    )
    const file = new File(['sheet'], 'staff.xlsx')
    fireEvent.change(screen.getByLabelText('Filled template'), { target: { files: [file] } })
    expect(await screen.findByText(/account ready to add/)).toBeInTheDocument()
    expect(screen.getByText('kim@example.test')).toBeInTheDocument()
    expect(screen.queryByText('Abcdefgh23456789')).not.toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Add these accounts' }))
    expect(await screen.findByText('Abcdefgh23456789')).toBeInTheDocument()
    const sent = calls.filter(call => call.url.endsWith('/admin/accounts/import'))
    expect(sent.map(call => (call.init?.body as FormData).get('apply'))).toEqual(['false', 'true'])
    fireEvent.click(screen.getByRole('button', { name: 'Done' }))
    expect(screen.queryByText('Abcdefgh23456789')).not.toBeInTheDocument()
  })

  it('is not offered to staff', async () => {
    serve('staff')
    window.history.replaceState(null, '', '/desk/accounts')
    render(<App />)
    await waitFor(() => expect(window.location.pathname).toBe('/desk'))
    expect(screen.queryByRole('link', { name: 'Accounts' })).not.toBeInTheDocument()
  })
})
