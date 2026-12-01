import { useState, type FormEvent, type ReactNode } from 'react'
import { Alert } from '@/components/page'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Select } from '@/components/ui/select'
import { cn } from '@/lib/utils'
import { Txt, useText } from '../../lib/i18n'
import { ChangePassword } from '../account/AccountSecurity'
import { useMe } from '../auth/queries'
import { BulkAdd } from './BulkAdd'
import { useShopBarangays } from '../rewards/queries'
import {
  generatePassword,
  useAccounts,
  useBanAccount,
  useCreateAccount,
  useDeleteAccount,
  useMoveAccount,
  useResetPassword,
  type Account,
  type AccountRole,
} from './queries'

const TABS: { role: AccountRole; label: string }[] = [
  { role: 'resident', label: 'Residents' },
  { role: 'staff', label: 'Staff' },
  { role: 'administrator', label: 'Admins' },
]

/** A password field with a Generate button. The value is shown so the administrator can pass it on in person. */
function PasswordField({
  value,
  onChange,
  label,
}: {
  value: string
  onChange: (value: string) => void
  label: string
}) {
  const t = useText()
  return (
    <div className="flex flex-wrap gap-2">
      <Input
        aria-label={t(label)}
        placeholder={t(label)}
        required
        minLength={12}
        maxLength={128}
        autoComplete="new-password"
        spellCheck={false}
        value={value}
        onChange={event => onChange(event.target.value)}
        className="min-w-48 flex-1 font-mono"
      />
      <Button type="button" variant="outline" className="grow basis-auto" onClick={() => onChange(generatePassword())}>
        <Txt>Generate</Txt>
      </Button>
    </div>
  )
}

function AddAccount() {
  const t = useText()
  const barangays = useShopBarangays()
  const create = useCreateAccount()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [role, setRole] = useState<'staff' | 'administrator'>('staff')
  const [barangay, setBarangay] = useState('')
  const [made, setMade] = useState('')
  function submit(event: FormEvent) {
    event.preventDefault()
    create.mutate(
      { email, password, role, ...(role === 'staff' && barangay ? { barangay_id: barangay } : {}) },
      {
        onSuccess: account => {
          setMade(account.email)
          setEmail('')
          setPassword('')
        },
      },
    )
  }
  return (
    <section className="edge space-y-3 rounded-2xl p-4">
      <h2 className="text-[17px] font-extrabold">
        <Txt>Add a staff account</Txt>
      </h2>
      <p className="text-[14px] text-muted-foreground">
        <Txt>
          Residents sign up themselves. Passwords need at least 12 characters: give it to the new staff member in
          person.
        </Txt>
      </p>
      <form onSubmit={submit} className="space-y-2.5">
        <Input
          aria-label={t('Email')}
          placeholder={t('Email')}
          type="email"
          required
          maxLength={320}
          autoComplete="off"
          value={email}
          onChange={event => setEmail(event.target.value)}
        />
        <PasswordField value={password} onChange={setPassword} label="Password" />
        <div className="grid gap-2.5 sm:grid-cols-2">
          <Select
            aria-label={t('Role')}
            value={role}
            onChange={event => setRole(event.target.value as 'staff' | 'administrator')}
          >
            <option value="staff">{t('Staff')}</option>
            <option value="administrator">{t('Administrator')}</option>
          </Select>
          {role === 'staff' && (
            <Select
              aria-label={t('Barangay')}
              required={(barangays.data ?? []).length > 0}
              value={barangay}
              onChange={event => setBarangay(event.target.value)}
            >
              <option value="">{t('Choose a barangay')}</option>
              {(barangays.data ?? []).map(item => (
                <option key={item.id} value={item.id}>
                  {item.name}
                </option>
              ))}
            </Select>
          )}
        </div>
        <Button type="submit" className="w-full" disabled={create.isPending}>
          <Txt>Add account</Txt>
        </Button>
      </form>
      {made && !create.isPending && !create.error && (
        <p role="status" className="text-[15px]">
          <strong>{made}</strong> · <Txt>Account added. They can sign in now.</Txt>
        </p>
      )}
      {create.error && (
        <Alert>
          <Txt>{create.error.message}</Txt>
        </Alert>
      )}
    </section>
  )
}

function Tag({ children, tone }: { children: ReactNode; tone?: 'danger' }) {
  return (
    <span
      className={cn(
        'rounded-md border-2 px-1.5 py-px text-[11px] font-extrabold tracking-[0.04em] uppercase',
        tone === 'danger' ? 'border-destructive/40 bg-destructive/10 text-destructive' : 'text-muted-foreground',
      )}
    >
      {children}
    </span>
  )
}

/** The actions for one account, shown under its row. Destructive ones ask a second time. */
function Manage({ account, onDone }: { account: Account; onDone: () => void }) {
  const t = useText()
  const barangays = useShopBarangays()
  const move = useMoveAccount(account.id)
  const reset = useResetPassword(account.id)
  const ban = useBanAccount(account.id)
  const remove = useDeleteAccount(account.id)
  const [barangay, setBarangay] = useState(account.barangay_id ?? '')
  const [password, setPassword] = useState('')
  const [confirmDelete, setConfirmDelete] = useState(false)
  const error = move.error ?? reset.error ?? ban.error ?? remove.error
  return (
    <div className="space-y-4 border-t-2 bg-muted/40 px-4 py-4">
      {account.role === 'staff' && (
        <form
          className="flex flex-wrap gap-2"
          onSubmit={event => {
            event.preventDefault()
            if (barangay) move.mutate(barangay)
          }}
        >
          <Select
            aria-label={t('Barangay')}
            value={barangay}
            onChange={event => setBarangay(event.target.value)}
            className="min-w-48 flex-1"
          >
            <option value="">{t('Choose a barangay')}</option>
            {(barangays.data ?? []).map(item => (
              <option key={item.id} value={item.id}>
                {item.name}
              </option>
            ))}
          </Select>
          <Button
            type="submit"
            variant="outline"
            className="grow basis-auto"
            disabled={move.isPending || !barangay || barangay === account.barangay_id}
          >
            <Txt>Move</Txt>
          </Button>
        </form>
      )}
      {!account.google && (
        <form
          className="space-y-2"
          onSubmit={event => {
            event.preventDefault()
            reset.mutate(password, { onSuccess: () => setPassword('') })
          }}
        >
          <PasswordField value={password} onChange={setPassword} label="New password" />
          <Button type="submit" variant="outline" className="w-full" disabled={reset.isPending || password.length < 12}>
            <Txt>Set new password</Txt>
          </Button>
          {reset.isSuccess && (
            <p role="status" className="text-[14px] text-muted-foreground">
              <Txt>Password changed. The account was signed out everywhere.</Txt>
            </p>
          )}
        </form>
      )}
      <div className="flex flex-wrap gap-2 *:grow *:basis-auto">
        <Button variant="outline" disabled={ban.isPending} onClick={() => ban.mutate(!account.banned)}>
          <Txt>{account.banned ? 'Lift ban' : 'Ban'}</Txt>
        </Button>
        {!confirmDelete && (
          <Button variant="outline" className="text-destructive" onClick={() => setConfirmDelete(true)}>
            <Txt>Delete account</Txt>
          </Button>
        )}
      </div>
      <p className="text-[13px] text-muted-foreground">
        <Txt>A banned account is signed out and cannot sign in. Its reports stay.</Txt>
      </p>
      {confirmDelete && (
        <div className="space-y-2 rounded-xl border-2 border-destructive/40 p-3">
          <p className="text-[14px] font-bold">
            <Txt>
              {account.role === 'resident'
                ? 'Deletes this resident and all their reports and photos. This cannot be undone.'
                : "Removes this account's email, password and sign-ins. Report histories keep their entries. This cannot be undone."}
            </Txt>
          </p>
          <div className="flex flex-wrap gap-2 *:grow *:basis-auto">
            <Button variant="outline" disabled={remove.isPending} onClick={() => setConfirmDelete(false)}>
              <Txt>Cancel</Txt>
            </Button>
            <Button
              variant="destructive"
              disabled={remove.isPending}
              onClick={() => remove.mutate(undefined, { onSuccess: onDone })}
            >
              <Txt>Delete permanently</Txt>
            </Button>
          </div>
        </div>
      )}
      {error && (
        <Alert>
          <Txt>{error.message}</Txt>
        </Alert>
      )}
    </div>
  )
}

/** Your own row: ban and delete never apply to yourself, so only your own password change is offered. */
function OwnAccount({ google }: { google: boolean }) {
  return (
    <div className="space-y-3 border-t-2 bg-muted/40 px-4 py-4">
      <p className="text-[14px] text-muted-foreground">
        <Txt>This is your account. Another administrator can ban or delete it, but you can't.</Txt>
      </p>
      {google ? (
        <p className="text-[14px] text-muted-foreground">
          <Txt>You sign in with Google, so there is no password to change here.</Txt>
        </p>
      ) : (
        <ChangePassword />
      )}
    </div>
  )
}

function AccountList() {
  const t = useText()
  const [role, setRole] = useState<AccountRole>('resident')
  const [search, setSearch] = useState('')
  const [open, setOpen] = useState('')
  const me = useMe().data
  const accounts = useAccounts(role, search.trim())
  const rows = accounts.data ?? []
  return (
    <section className="edge overflow-hidden rounded-2xl">
      <div className="space-y-3 p-4 pb-3">
        <h2 className="text-[17px] font-extrabold">
          <Txt>Accounts</Txt>
        </h2>
        <div role="tablist" aria-label={t('Account type')} className="grid grid-cols-3 gap-1.5">
          {TABS.map(tab => (
            <button
              key={tab.role}
              type="button"
              role="tab"
              aria-selected={role === tab.role}
              onClick={() => {
                setRole(tab.role)
                setOpen('')
              }}
              className={cn(
                'min-h-11 rounded-xl border-2 px-2 text-[13px] leading-tight font-extrabold',
                role === tab.role
                  ? 'border-[#84d8ff] bg-sky-soft text-link dark:border-[#3f8db5]'
                  : 'text-muted-foreground',
              )}
            >
              <Txt>{tab.label}</Txt>
            </button>
          ))}
        </div>
        <Input
          type="search"
          aria-label={t('Search by email')}
          placeholder={t('Search by email')}
          value={search}
          onChange={event => setSearch(event.target.value)}
        />
      </div>
      {accounts.error ? (
        <Alert className="m-4">
          <Txt>{accounts.error.message}</Txt>
        </Alert>
      ) : rows.length === 0 && !accounts.isPending ? (
        <p className="px-4 pb-5 text-[15px] text-muted-foreground">
          <Txt>No accounts found.</Txt>
        </p>
      ) : (
        <ul className="divide-y-2 border-t-2">
          {rows.map(account => (
            <li key={account.id}>
              <div className="flex items-center justify-between gap-3 px-4 py-3">
                <span className="min-w-0">
                  <span className="block truncate text-[15px] font-extrabold">{account.email}</span>
                  <span className="mt-1 flex flex-wrap items-center gap-1.5 text-[13px] text-muted-foreground">
                    {account.barangay && <span>{account.barangay}</span>}
                    {account.role === 'resident' && (
                      <span>
                        {account.reports} <Txt>{account.reports === 1 ? 'report' : 'reports'}</Txt>
                      </span>
                    )}
                    {account.id === me?.id && (
                      <Tag>
                        <Txt>You</Txt>
                      </Tag>
                    )}
                    {account.google && <Tag>Google</Tag>}
                    {account.banned && (
                      <Tag tone="danger">
                        <Txt>Banned</Txt>
                      </Tag>
                    )}
                  </span>
                </span>
                <Button
                  size="sm"
                  variant={open === account.id ? 'tinted' : 'outline'}
                  aria-expanded={open === account.id}
                  onClick={() => setOpen(open === account.id ? '' : account.id)}
                >
                  <Txt>Manage</Txt>
                </Button>
              </div>
              {open === account.id &&
                (account.id === me?.id ? (
                  <OwnAccount google={account.google} />
                ) : (
                  <Manage key={account.id} account={account} onDone={() => setOpen('')} />
                ))}
            </li>
          ))}
        </ul>
      )}
      {rows.length >= 100 && (
        <p className="border-t-2 px-4 py-3 text-[13px] text-muted-foreground">
          <Txt>Showing the first 100. Search by email to find others.</Txt>
        </p>
      )}
    </section>
  )
}

/** Administrators only: add staff, and move, reset, ban or delete any account but their own. */
export function AccountsPage() {
  return (
    <div className="mx-auto max-w-3xl space-y-4 p-5 md:p-8">
      <h1 className="display text-[30px] leading-tight">
        <Txt>Accounts</Txt>
      </h1>
      <AddAccount />
      <BulkAdd />
      <AccountList />
    </div>
  )
}
