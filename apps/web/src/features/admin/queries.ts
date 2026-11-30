import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api, post } from '../../lib/api'

export type AccountRole = 'resident' | 'staff' | 'administrator'
export type Account = {
  id: string
  email: string
  role: AccountRole
  barangay_id: string | null
  barangay: string | null
  google: boolean
  banned: boolean
  reports: number
}
export type NewAccount = {
  email: string
  password: string
  role: 'staff' | 'administrator'
  barangay_id?: string
}

const all = ['admin', 'accounts'] as const

export const useAccounts = (role: AccountRole, search: string) =>
  useQuery({
    queryKey: [...all, role, search],
    queryFn: () => api<Account[]>(`/admin/accounts?${new URLSearchParams({ role, ...(search ? { q: search } : {}) })}`),
    placeholderData: previous => previous,
  })

function useAccountMutation<Input, Output>(mutationFn: (input: Input) => Promise<Output>) {
  const client = useQueryClient()
  return useMutation({ mutationFn, onSuccess: () => client.invalidateQueries({ queryKey: all }) })
}

export const useCreateAccount = () => useAccountMutation((body: NewAccount) => post<Account>('/admin/accounts', body))

export const useMoveAccount = (id: string) =>
  useAccountMutation((barangay_id: string) =>
    api<Account>(`/admin/accounts/${id}`, { method: 'PATCH', body: JSON.stringify({ barangay_id }) }),
  )

export const useResetPassword = (id: string) =>
  useAccountMutation((password: string) => post<void>(`/admin/accounts/${id}/password`, { password }))

export const useBanAccount = (id: string) =>
  useAccountMutation((banned: boolean) => post<Account>(`/admin/accounts/${id}/ban`, { banned }))

export const useDeleteAccount = (id: string) =>
  useAccountMutation(() => api<void>(`/admin/accounts/${id}`, { method: 'DELETE' }))

/** A random 16-character password for a new account, from the browser's secure generator. */
export function generatePassword() {
  const letters = 'abcdefghjkmnpqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789'
  const bytes = crypto.getRandomValues(new Uint32Array(16))
  return Array.from(bytes, value => letters[value % letters.length]).join('')
}
