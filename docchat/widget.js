// One line on any website:
// <script src="https://your-docchat/widget.js" data-site="SITE_ID" data-color="#0b6e4f" data-title="پشتیبانی" defer></script>
(() => {
  const script = document.currentScript
  const base = new URL(script.src).origin
  const site = script.dataset.site
  const color = CSS.supports('color', script.dataset.color || '') ? script.dataset.color : '#0b6e4f'
  let conversation = null

  const el = (tag, props = {}, ...children) => {
    const node = Object.assign(document.createElement(tag), props)
    node.append(...children)
    return node
  }

  const icon = path => {
    const box = el('span', { className: 'icon' }) // fixed drawings from this file, never text from outside
    box.innerHTML = `<svg viewBox="0 0 24 24" width="24" height="24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${path}"/></svg>`
    return box
  }
  // Fonts of a shadow root have to be known to the whole page. The name is our own, so nothing on the website changes.
  document.fonts.add(new FontFace('DocChat Vazirmatn', `url(${base}/vazirmatn.woff2)`, { weight: '100 900' }))

  // A shadow root keeps the styles of the website and of the chat apart.
  const host = el('div')
  const root = host.attachShadow({ mode: 'open' })
  const log = el('div', { className: 'log' })
  log.setAttribute('role', 'log')
  log.append(el('p', {}, 'هر سؤالی داری بپرس. جواب‌ها از روی اطلاعات همین سایت‌اند.'))
  const input = el('input', { maxLength: 500, required: true, placeholder: 'سؤالت را بنویس', ariaLabel: 'سؤال' })
  const send = el('button', { className: 'main', ariaLabel: 'بپرس' }, icon('M12 19V5M6 11l6-6 6 6'))
  const form = el('form', {}, input, send)
  const close = el('button', { type: 'button', ariaLabel: 'بستن' }, icon('M6 6l12 12M18 6L6 18'))
  const panel = el('section', { hidden: true, ariaLabel: script.dataset.title || 'پشتیبانی' },
    el('header', {}, el('strong', {}, script.dataset.title || 'پشتیبانی'), close), log, form)
  const open = el('button', { className: 'open main', ariaLabel: 'باز کردن گفتگو' }, icon('M20 4H4v12h4v4l5-4h7z'))
  root.append(el('style', { textContent: `
:host { all: initial; position: fixed; inset: auto 16px 16px auto; z-index: 2147483000; direction: rtl; font: 15px/1.7 'DocChat Vazirmatn', Tahoma, sans-serif; color: #18211c; }
    * { box-sizing: border-box; font: inherit; } [hidden] { display: none !important; }
    section { display: flex; flex-direction: column; width: min(368px, calc(100vw - 32px)); height: min(560px, calc(100dvh - 32px)); background: #fff; border-radius: 18px; overflow: hidden; box-shadow: 0 0 0 1px #18211c14, 0 16px 48px #18211c2e; }
    @media (prefers-reduced-motion: no-preference) { section { animation: rise .3s cubic-bezier(.22, 1, .36, 1); } @keyframes rise { from { opacity: 0; transform: translateY(12px); } } }
    header { display: flex; justify-content: space-between; align-items: center; padding: 8px 20px 8px 8px; background: ${color}; color: #fff; }
    strong { font-weight: 600; font-size: 16px; } .icon { display: grid; place-items: center; } button { min-height: 44px; min-width: 44px; border: 0; border-radius: 12px; background: none; color: inherit; cursor: pointer; }
    .main { background: ${color}; color: #fff; padding: 0 10px; } .open { width: 60px; height: 60px; border-radius: 50%; padding: 0; box-shadow: 0 6px 20px #18211c40; }
    .log { flex: 1; overflow-y: auto; padding: 16px; display: flex; flex-direction: column; gap: 12px; } p { margin: 0; color: #55615a; }
    .log > div { max-width: 88%; padding: 10px 14px; border-radius: 4px 14px 14px 14px; background: #edf0ec; white-space: pre-wrap; overflow-wrap: anywhere; align-self: flex-end; }
    .log > .mine { background: ${color}; color: #fff; align-self: flex-start; border-radius: 14px 4px 14px 14px; } a { color: inherit; }
    small { display: block; width: fit-content; font-size: 13px; margin-top: 8px; padding: 0 6px; background: linear-gradient(transparent 12%, #ffe98a 12% 88%, transparent 88%); }
    form { display: flex; gap: 8px; padding: 12px; } .log form { padding: 0; } input { flex: 1; min-width: 0; min-height: 44px; padding: 0 14px; border: 1px solid #879189; border-radius: 12px; background: #fff; color: inherit; }
    :focus-visible { outline: 3px solid #18211c; outline-offset: 2px; } button:disabled { opacity: .5; }` }), panel, open)

  const show = visible => {
    panel.hidden = !visible
    open.hidden = visible
    if (visible) input.focus()
    else open.focus()
  }
  open.onclick = () => show(true)
  close.onclick = () => show(false)
  root.addEventListener('keydown', event => { if (event.key === 'Escape') show(false) })

  const bubble = (text, mine) => {
    const node = el('div', { className: mine ? 'mine' : '' }, text)
    log.append(node)
    log.scrollTop = log.scrollHeight
    return node
  }

  const post = (path, body) => fetch(`${base}/public/${site}/${path}`, {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
  })

  async function* events(response) {
    const reader = response.body.pipeThrough(new TextDecoderStream()).getReader()
    let buffer = ''
    for (;;) {
      const { value, done } = await reader.read()
      if (done) return
      buffer += value
      const parts = buffer.split('\n\n')
      buffer = parts.pop()
      for (const part of parts) {
        const [, kind, data] = part.match(/^event: (.+)\ndata: (.+)$/s)
        yield [kind, JSON.parse(data)]
      }
    }
  }

  function askForContact() {
    const contact = el('input', { maxLength: 100, minLength: 5, required: true, placeholder: 'شماره یا ایمیل', ariaLabel: 'شماره یا ایمیل' })
    const button = el('button', { className: 'main' }, 'بفرست')
    const box = el('form', {}, contact, button)
    box.onsubmit = async event => {
      event.preventDefault()
      button.disabled = true
      const sent = await post('contact', { conversation, contact: contact.value }).then(r => r.ok, () => false)
      if (sent) box.replaceWith(el('div', {}, 'رسید. به‌زودی جواب می‌دهیم.'))
      else button.disabled = false
    }
    log.append(box)
    log.scrollTop = log.scrollHeight
  }

  form.onsubmit = async event => {
    event.preventDefault()
    const question = input.value.trim()
    if (question.length < 2 || send.disabled) return
    input.value = ''
    send.disabled = true
    bubble(question, true)
    const answer = bubble('...')
    let text = '', finished = false
    try {
      const response = await post('chat', { question, conversation })
      if (!response.ok) throw new Error((await response.json().catch(() => ({}))).detail)
      for await (const [kind, data] of events(response)) {
        if (kind === 'start') conversation = data.conversation
        if (kind === 'text') answer.textContent = text += data
        if (kind === 'failed') throw new Error(data)
        if (kind === 'done') {
          finished = true
          for (const source of data.sources) {
            const label = source.title + (source.page ? `، صفحه‌ی ${source.page.toLocaleString('fa-IR')}` : '')
            answer.append(el('small', {}, source.url ? el('a', { href: source.url }, label) : label))
          }
          if (!data.answered) askForContact()
        }
      }
      if (!finished) throw new Error()
    } catch (error) {
      answer.textContent = typeof error.message === 'string' && /[آ-ی]/.test(error.message) ? error.message : 'ارتباط قطع شد؛ دوباره امتحان کن'
    }
    send.disabled = false
    log.scrollTop = log.scrollHeight
  }

  document.body.append(host)
})()
