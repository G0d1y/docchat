'use client'
import { FileText, Plus } from 'lucide-react'
import { useCallback, useEffect, useState } from 'react'

interface Site { id: string; name: string; origin: string; tokens_today: number; daily_tokens: number; demo: boolean }
interface Doc { name: string; title: string; chunks: number }
interface Report { questions: number; answered: number; unanswered: { question: string; times: number }[]; waiting: { contact: string; question: string }[] }

const fa = (n: number) => n.toLocaleString('fa-IR')

class Refused extends Error {
  constructor(message: string, readonly status: number) { super(message) }
}

async function api<T>(key: string, path: string, init: RequestInit = {}): Promise<T> {
  const response = await fetch(`/api${path}`, { ...init, headers: { Authorization: `Bearer ${key}` } })
    .catch(() => { throw new Refused('ارتباط با سرور برقرار نشد', 0) })
  const body = await response.json().catch(() => null)
  if (!response.ok) throw new Refused(typeof body?.detail === 'string' ? body.detail : 'یک مشکل پیش آمد', response.status)
  return body
}

export default function Panel() {
  // Kept for this tab only: closing it logs out.
  const [key, setKey] = useState<string | null>(null)
  const [data, setData] = useState<{ site: Site; docs: Doc[]; report: Report }>()
  const [problem, setProblem] = useState('')
  const [busy, setBusy] = useState(false)

  const load = useCallback(async (key: string) => {
    const [site, docs, report] = await Promise.all([api<Site>(key, '/site'), api<Doc[]>(key, '/documents'), api<Report>(key, '/report')])
    setData({ site, docs, report })
  }, [])

  const run = useCallback(async (work: () => Promise<unknown>) => {
    setBusy(true)
    setProblem('')
    try { await work() } catch (error) {
      setProblem((error as Error).message)
      if (error instanceof Refused && error.status === 401) { sessionStorage.removeItem('key'); setKey(''); setData(undefined) }
    }
    setBusy(false)
  }, [])

  useEffect(() => {
    const saved = sessionStorage.getItem('key') ?? ''
    setKey(saved)
    if (saved) run(() => load(saved))
  }, [load, run])

  if (key === null) return null
  if (!key || !data) return (
    <main className="enter">
      <h1>پنل DocChat</h1>
      <section>
        {key && !problem ? <p>در حال آماده شدن...</p> : (
          <form onSubmit={e => {
            e.preventDefault()
            const typed = String(new FormData(e.currentTarget).get('key')).trim()
            run(async () => { await load(typed); sessionStorage.setItem('key', typed); setKey(typed) })
          }}>
            <label><span className="soft">کلید سایت</span><input name="key" type="password" dir="ltr" required autoComplete="current-password" /></label>
            {problem && <p role="alert" className="problem">{problem}</p>}
            <button className="main" disabled={busy}>ورود</button>
          </form>
        )}
      </section>
    </main>
  )

  const { site, docs, report } = data
  const upload = (files: FileList) => run(async () => {
    try {
      for (const file of files) {
        const body = new FormData()
        body.append('file', file)
        await api(key, '/documents', { method: 'POST', body }).catch(e => { throw new Refused(`${file.name}: ${e.message}`, e.status) })
      }
    } finally { await load(key) }
  })

  return (
    <main>
      <div className="row"><h1>{site.name}</h1><button onClick={() => { sessionStorage.removeItem('key'); setKey(''); setData(undefined) }}>خروج</button></div>
      {site.demo && <p role="status" className="note">حالت آزمایشی: هوش مصنوعی وصل نیست و جواب‌ها فقط متن سندها هستند.</p>}
      {problem && <p role="alert" className="problem">{problem}</p>}

      <section>
        <h2>۳۰ روز گذشته</h2>
        <dl className="numbers">
          <div><dt>سؤال</dt><dd>{fa(report.questions)}</dd></div>
          <div><dt>جواب از روی سندها</dt><dd>{fa(report.answered)}</dd></div>
          <div><dt>منتظر یک انسان</dt><dd>{fa(report.waiting.length)}</dd></div>
        </dl>
      </section>

      <div className="two">
        <section>
          <div className="row">
            <h2>سندها</h2>
            <label className="file main"><Plus size={16} strokeWidth={1.5} />{busy ? 'کمی صبر کن' : 'افزودن سند'}
              <input type="file" multiple accept=".pdf,.docx,.txt,.md" disabled={busy} onChange={e => { const files = e.target.files; if (files?.length) upload(files).then(() => { e.target.value = '' }) }} />
            </label>
          </div>
          {docs.length === 0 && <p className="soft">هنوز سندی نیست. قیمت‌ها، قوانین و سؤال‌های پرتکرار را اضافه کن.</p>}
          <ul>{docs.map(d => (
            <li key={d.name}><span className="doc"><FileText size={18} strokeWidth={1.5} /><span><bdi>{d.title}</bdi><small>{fa(d.chunks)} تکه</small></span></span>
              <button disabled={busy} onClick={() => confirm(`«${d.title}» حذف شود؟`) && run(async () => { await api(key, `/documents/${encodeURIComponent(d.name)}`, { method: 'DELETE' }); await load(key) })}>حذف</button>
            </li>
          ))}</ul>
        </section>

        <section>
          <h2>جای خالی در سندها</h2>
          {report.unanswered.length === 0 && report.waiting.length === 0 && <p className="soft">سؤالی بی‌جواب نمانده است.</p>}
          {report.unanswered.length > 0 && <><p className="soft">این‌ها را پرسیده‌اند و جوابی نبود:</p>
            <ul>{report.unanswered.map(u => <li key={u.question}><span><mark>{u.question}</mark></span><span className="soft">{fa(u.times)} بار</span></li>)}</ul></>}
          {report.waiting.length > 0 && <><h3>منتظر جواب یک انسان</h3>
            <ul>{report.waiting.map((w, i) => <li key={i}><span>{w.question}</span><bdi className="soft">{w.contact}</bdi></li>)}</ul></>}
        </section>
      </div>

      <section>
        <h2>گذاشتن روی سایت</h2>
        <p className="soft">این خط را قبل از پایان body در <bdi>{site.origin}</bdi> بگذار:</p>
        <code>{`<script src="${location.origin}/widget.js" data-site="${site.id}" defer></script>`}</code>
        <div aria-hidden className="budget"><i style={{ width: `${Math.min(100, site.tokens_today / site.daily_tokens * 100)}%` }} /></div>
        <p className="soft">مصرف امروز: {fa(site.tokens_today)} از {fa(site.daily_tokens)} توکن</p>
      </section>
    </main>
  )
}
