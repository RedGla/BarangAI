import { useRef, useState } from 'react'
import { CircleAlert, CircleCheck, Download, FileUp, LoaderCircle } from 'lucide-react'
import { Alert } from '@/components/page'
import { Button, buttonVariants } from '@/components/ui/button'
import { cn } from '@/lib/utils'
import { Txt, useText } from '../../lib/i18n'
import { TEMPLATE_URL, useImportAccounts, type ImportedAccount, type ImportResult, type ImportRow } from './queries'

/** The new passwords as a CSV, for handing out in person. Quotes every value so commas in names stay put. */
function downloadPasswords(accounts: ImportedAccount[]) {
  const quote = (value: string | null) => `"${(value ?? '').replaceAll('"', '""')}"`
  const lines = [
    'Email,Role,Barangay,Password',
    ...accounts.map(item => [item.email, item.role, item.barangay, item.password].map(quote).join(',')),
  ]
  const url = URL.createObjectURL(new Blob([lines.join('\r\n')], { type: 'text/csv' }))
  const link = Object.assign(document.createElement('a'), { href: url, download: 'barangai-new-staff-passwords.csv' })
  link.click()
  URL.revokeObjectURL(url)
}

function Preview({ rows }: { rows: ImportRow[] }) {
  const t = useText()
  return (
    <ul className="max-h-80 divide-y-2 overflow-y-auto rounded-xl border-2">
      {rows.map(row => (
        <li key={row.row} className="flex items-start gap-2.5 px-3 py-2.5">
          {row.error ? (
            <CircleAlert className="mt-0.5 size-4 shrink-0 text-destructive" aria-label={t('Problem')} />
          ) : (
            <CircleCheck className="mt-0.5 size-4 shrink-0 text-[var(--status-resolved)]" aria-label={t('Ready')} />
          )}
          <span className="min-w-0 flex-1">
            <span className="block truncate text-[14px] font-extrabold">{row.email || '—'}</span>
            <span className="block text-[13px] text-muted-foreground">
              <Txt>Row</Txt> {row.row} · <Txt>{row.role === 'administrator' ? 'Administrator' : 'Staff'}</Txt>
              {row.barangay && ` · ${row.barangay}`}
            </span>
            {row.error && (
              <span className="block text-[13px] font-bold text-destructive">
                <Txt>{row.error}</Txt>
              </span>
            )}
          </span>
        </li>
      ))}
    </ul>
  )
}

/** Many staff and administrator accounts at once: download the template, upload it, check every row, then add. */
export function BulkAdd() {
  const t = useText()
  const importer = useImportAccounts()
  const input = useRef<HTMLInputElement>(null)
  const [file, setFile] = useState<File | null>(null)
  // Kept here, not read from the mutation, so the preview stays on screen while Add runs.
  const [result, setResult] = useState<ImportResult | null>(null)
  const problems = result?.rows.filter(row => row.error).length ?? 0
  const created = result?.created ?? []

  function choose(picked: File | undefined) {
    if (!picked) return
    setFile(picked)
    setResult(null)
    importer.mutate({ file: picked, apply: false }, { onSuccess: setResult })
  }
  function reset() {
    setFile(null)
    setResult(null)
    importer.reset()
    if (input.current) input.current.value = ''
  }

  return (
    <section className="edge space-y-3 rounded-2xl p-4">
      <h2 className="text-[17px] font-extrabold">
        <Txt>Add many staff</Txt>
      </h2>
      {created.length > 0 ? (
        <>
          <p role="status" className="text-[15px] font-bold text-[var(--status-resolved)]">
            {created.length} <Txt>{created.length === 1 ? 'account added.' : 'accounts added.'}</Txt>
          </p>
          <Alert>
            <Txt>
              These passwords are shown only once. Download the list, give each password to its owner in person, then
              delete the file.
            </Txt>
          </Alert>
          <ul className="max-h-80 divide-y-2 overflow-y-auto rounded-xl border-2">
            {created.map(item => (
              <li key={item.email} className="flex flex-wrap items-center justify-between gap-x-3 gap-y-1 px-3 py-2.5">
                <span className="min-w-0 truncate text-[14px] font-extrabold">{item.email}</span>
                <code className="font-mono text-[14px] select-all">{item.password}</code>
              </li>
            ))}
          </ul>
          <div className="grid gap-2.5 sm:grid-cols-2">
            <Button type="button" onClick={() => downloadPasswords(created)}>
              <Download />
              <Txt>Download password list</Txt>
            </Button>
            <Button type="button" variant="outline" onClick={reset}>
              <Txt>Done</Txt>
            </Button>
          </div>
        </>
      ) : (
        <>
          <p className="text-[14px] text-muted-foreground">
            <Txt>
              Fill in the template with one row per person, then upload it. You check every row before anything is
              saved, and BarangAI makes each password.
            </Txt>
          </p>
          <div className="grid gap-2.5 sm:grid-cols-2">
            <a href={TEMPLATE_URL} download className={cn(buttonVariants({ variant: 'outline' }), 'w-full')}>
              <Download />
              <Txt>Download template</Txt>
            </a>
            <Button
              type="button"
              variant="outline"
              className="w-full"
              disabled={importer.isPending}
              onClick={() => input.current?.click()}
            >
              {importer.isPending && !result ? <LoaderCircle className="animate-spin" /> : <FileUp />}
              <Txt>Upload filled template</Txt>
            </Button>
            <input
              ref={input}
              type="file"
              accept=".xlsx,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
              className="sr-only"
              aria-label={t('Filled template')}
              tabIndex={-1}
              onChange={event => choose(event.target.files?.[0])}
            />
          </div>
          {importer.error && (
            <Alert>
              <Txt>{importer.error.message}</Txt>
            </Alert>
          )}
          {result && file && (
            <div className="space-y-2.5">
              <p className="text-[15px] font-bold">
                {problems > 0 ? (
                  <span className="text-destructive">
                    {problems} <Txt>{problems === 1 ? 'row needs fixing.' : 'rows need fixing.'}</Txt>{' '}
                    <Txt>Fix the file and upload it again. Nothing was saved.</Txt>
                  </span>
                ) : (
                  <>
                    {result.rows.length}{' '}
                    <Txt>{result.rows.length === 1 ? 'account ready to add.' : 'accounts ready to add.'}</Txt>
                  </>
                )}
              </p>
              <Preview rows={result.rows} />
              {problems === 0 && (
                <Button
                  type="button"
                  className="w-full"
                  disabled={importer.isPending}
                  onClick={() => importer.mutate({ file, apply: true }, { onSuccess: setResult })}
                >
                  {importer.isPending && <LoaderCircle className="animate-spin" />}
                  <Txt>Add these accounts</Txt>
                </Button>
              )}
            </div>
          )}
        </>
      )}
    </section>
  )
}
