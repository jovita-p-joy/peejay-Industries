import { useEffect, useState } from 'react'
import { api, hasToken, setToken } from './api'
import Sheet from './Sheet.jsx'
import { Trash, Pencil, Restore, Box, Tag, IconBtn } from './icons.jsx'
import { SearchPanel, EMPTY, toBody } from './Search.jsx'

const enc = encodeURIComponent
const EXPECTED_API = 1 // the backend version these screens need (see /version in main.py)
// an attribute saved by an older version has no scope; those were product attributes
const inScope = (attrs, scope) => attrs.filter(a => (a.scope || 'product') === scope)
const when = d => new Date(d + 'Z').toLocaleDateString()
const details = c => Object.entries(c.extra || {}).map(([k, v]) => `${k}: ${v}`).join(' · ')

// shown on every page when the backend is stopped, or older than the screens
function Banner({ status }) {
  if (status === 'old') return (
    <div className="banner noprint"><b>The backend is an older version than these screens.</b> Replace <code>main.py</code>, <code>db.py</code> and <code>costing.py</code> in your backend folder with the latest ones, stop the backend (Ctrl+C) and start it again with <code>python -m uvicorn main:app --reload</code>.</div>
  )
  if (status === 'down') return (
    <div className="banner noprint"><b>Can’t reach the backend.</b> Start it in the backend folder with <code>python -m uvicorn main:app --reload</code>.</div>
  )
  return null
}

function Login({ onDone }) {
  const [pw, setPw] = useState('')
  const [err, setErr] = useState('')
  const go = async e => {
    e.preventDefault()
    try { setToken((await api.post('/login', { password: pw })).token); onDone() }
    catch (x) { setErr(x.message) }
  }
  return (
    <div className="login">
      <form className="card" onSubmit={go}>
        <div className="logo">P</div>
        <h1>Peejay Industries</h1>
        <p className="muted">Costing sheets</p>
        <input type="password" placeholder="Admin password" value={pw} onChange={e => setPw(e.target.value)} autoFocus />
        {err && <p className="err">{err}</p>}
        <button className="primary">Sign in</button>
      </form>
    </div>
  )
}

const Search = ({ value, onChange, placeholder }) => (
  <input className="search" placeholder={placeholder} value={value} onChange={e => onChange(e.target.value)} />
)

// top bar for sub-pages: the back arrow always sits on the left
const PageBar = ({ title, onBack }) => (
  <div className="bar"><button className="link" onClick={onBack}>← Back</button><h2>{title}</h2></div>
)

// a tile with the edit and delete icons lined up on the right
function Tile({ title, sub, onOpen, onEdit, onTrash }) {
  return (
    <div className="tile">
      <button className="tile-main" onClick={onOpen}><b>{title}</b>{sub && <span className="muted">{sub}</span>}</button>
      <div className="tile-actions">
        <IconBtn title="Edit" onClick={onEdit}><Pencil /></IconBtn>
        <IconBtn title="Move to recycle bin" danger onClick={onTrash}><Trash /></IconBtn>
      </div>
    </div>
  )
}

function BinList({ items, onRestore, onErase }) {
  if (!items.length) return <p className="muted">The recycle bin is empty.</p>
  return (
    <div className="card bin">
      {items.map(i => (
        <div className="bin-row" key={i.id}>
          <div><b>{i.name}</b><span className="muted"> · deleted {when(i.deleted_at)}</span></div>
          <div className="tile-actions">
            <IconBtn title="Restore" onClick={() => onRestore(i)}><Restore /></IconBtn>
            <IconBtn title="Delete forever" danger onClick={() => onErase(i)}><Trash /></IconBtn>
          </div>
        </div>
      ))}
    </div>
  )
}

const AttributesButton = ({ onClick }) => (
  <button className="ghost bin-btn" onClick={onClick}><Tag /> Attributes</button>
)

const BinButton = ({ count, onClick }) => (
  <button className="ghost bin-btn" onClick={onClick}>
    <Box /> Recycle bin{count > 0 && <span className="badge">{count}</span>}
  </button>
)

/* ---------- the "Add field" rows, shared by the client form and the product form ---------- */
const NEW = '__new'
const toRows = (extra, attrs, skip = []) => {
  const saved = new Set(attrs.map(a => a.name.toLowerCase()))
  return Object.entries(extra || {}).filter(([k]) => !skip.includes(k))
    .map(([k, v]) => ({ name: k, value: v, mode: saved.has(k.toLowerCase()) ? 'saved' : NEW, keep: false }))
}
// builds the details object, and saves to the list any new attribute the user ticked "Save to list" on
const collect = async (rows, scope) => {
  const extra = {}
  for (const r of rows) {
    const n = r.name.trim()
    if (!n || r.value === '') continue
    if (r.mode === NEW && r.keep) await api.post('/attributes', { name: n, scope })
    extra[n] = r.value
  }
  return extra
}

function AttrFields({ rows, setRows, attrs }) {
  const patch = (i, p) => setRows(rows.map((r, j) => j === i ? { ...r, ...p } : r))
  // reading order on every row: attribute, then its name (only for a new one), then its value
  return (
    <div className="attr-fields">
      {rows.map((r, i) => (
        <div className={'attr-row' + (r.mode === NEW ? ' is-new' : '')} key={i}>
          <select aria-label="Attribute" value={r.mode === NEW ? NEW : r.name}
            onChange={e => e.target.value === NEW ? patch(i, { mode: NEW, name: '' }) : patch(i, { mode: 'saved', name: e.target.value })}>
            <option value="" disabled>Choose attribute…</option>
            {attrs.map(a => <option key={a.id} value={a.name}>{a.name}</option>)}
            <option value={NEW}>+ New attribute…</option>
          </select>
          {r.mode === NEW && (
            <input className="attr-name" aria-label="Attribute name" placeholder="New attribute name" value={r.name} onChange={e => patch(i, { name: e.target.value })} />
          )}
          <input className="attr-value" aria-label="Value" placeholder="Value" value={r.value} onChange={e => patch(i, { value: e.target.value })} />
          <IconBtn title="Remove field" onClick={() => setRows(rows.filter((_, j) => j !== i))}>×</IconBtn>
          {r.mode === NEW && (
            <label className="check save-line" title="Tick to offer this attribute in the dropdown from now on. Leave unticked for a one-off.">
              <input type="checkbox" checked={r.keep} onChange={e => patch(i, { keep: e.target.checked })} /> Save to list
            </label>
          )}
        </div>
      ))}
      <button type="button" className="link add-field" onClick={() => setRows([...rows, { name: '', value: '', mode: attrs.length ? 'saved' : NEW, keep: false }])}>+ Add field</button>
    </div>
  )
}

const NameField = ({ value, onChange }) => (
  <label className="name-field">
    <span>Name <i>(required)</i></span>
    <input value={value} onChange={e => onChange(e.target.value)} autoFocus />
  </label>
)

/* ---------- client form: Name, Date and Add field ---------- */
function ClientForm({ initial, attrs, onSaved }) {
  const [name, setName] = useState(initial?.name || '')
  const [date, setDate] = useState(initial?.extra?.date || '')
  const [rows, setRows] = useState(() => toRows(initial?.extra, attrs, ['date']))
  const [err, setErr] = useState('')
  const save = async () => {
    try {
      const extra = await collect(rows, 'client')
      if (date) extra.date = date
      const body = { name, extra }
      onSaved(initial?.id ? await api.put('/clients/' + initial.id, body) : await api.post('/clients', body))
    } catch (x) { setErr(x.message) }
  }
  return (
    <div className="card form">
      <NameField value={name} onChange={setName} />
      <label className="date-field"><span>Date</span><input type="date" value={date} onChange={e => setDate(e.target.value)} /></label>
      <AttrFields rows={rows} setRows={setRows} attrs={attrs} />
      {err && <p className="err">{err}</p>}
      <div className="row"><button className="primary" onClick={save}>Save client</button></div>
    </div>
  )
}

/* ---------- product form: Name and Add field ---------- */
function ProductForm({ initial, attrs, onSaved }) {
  const [name, setName] = useState(initial?.name || '')
  const [rows, setRows] = useState(() => toRows(initial?.extra, attrs))
  const [err, setErr] = useState('')
  const save = async () => {
    if (!name.trim()) return setErr('Product name is required')
    try {
      const extra = await collect(rows, 'product')
      // a product being edited has an id; a new one only knows which client it belongs to
      onSaved(initial?.id
        ? await api.put('/products/' + initial.id, { name, extra })
        : await api.post(`/clients/${initial.client_id}/products`, { name, extra }))
    } catch (x) { setErr(x.message) }
  }
  return (
    <div className="card form">
      <NameField value={name} onChange={setName} />
      <AttrFields rows={rows} setRows={setRows} attrs={attrs} />
      {err && <p className="err">{err}</p>}
      <div className="row"><button className="primary" onClick={save}>{initial?.id ? 'Save product' : 'Create product'}</button></div>
    </div>
  )
}

/* ---------- attributes: one section for clients, one for products ---------- */
function AttrSection({ title, hint, scope, attrs, reload }) {
  const [edit, setEdit] = useState(null)
  const [draft, setDraft] = useState('')
  const [adding, setAdding] = useState('')
  const [err, setErr] = useState('')
  const add = async () => {
    if (!adding.trim()) return
    try { await api.post('/attributes', { name: adding, scope }); setAdding(''); setErr(''); reload() } catch (x) { setErr(x.message) }
  }
  const rename = async () => {
    try { await api.put('/attributes/' + edit, { name: draft }); setEdit(null); setErr(''); reload() } catch (x) { setErr(x.message) }
  }
  return (
    <section className="attr-section">
      <h3>{title}</h3>
      <p className="muted">{hint}</p>
      <div className="card row">
        <input placeholder={`New ${scope} attribute, e.g. ${scope === 'client' ? 'Region' : 'Colour'}`} value={adding}
          onChange={e => setAdding(e.target.value)} onKeyDown={e => e.key === 'Enter' && add()} />
        <button className="primary" onClick={add}>+ Add attribute</button>
      </div>
      {err && <p className="err">{err}</p>}
      {!attrs.length && <p className="muted">Nothing saved yet.</p>}
      {attrs.length > 0 && (
        <div className="card bin">
          {attrs.map(a => (
            <div className="bin-row" key={a.id}>
              {edit === a.id ? (
                <div className="row grow">
                  <input autoFocus value={draft} onChange={e => setDraft(e.target.value)} onKeyDown={e => e.key === 'Enter' && rename()} />
                  <button className="primary" onClick={rename}>Save</button>
                  <button className="ghost" onClick={() => setEdit(null)}>Cancel</button>
                </div>
              ) : (
                <>
                  <b>{a.name}</b>
                  <div className="tile-actions">
                    <IconBtn title="Rename" onClick={() => { setEdit(a.id); setDraft(a.name) }}><Pencil /></IconBtn>
                    <IconBtn title="Remove from dropdown" danger onClick={async () => {
                      if (window.confirm(`Remove "${a.name}" from the dropdown? Values already saved stay.`)) { await api.del('/attributes/' + a.id); reload() }
                    }}><Trash /></IconBtn>
                  </div>
                </>
              )}
            </div>
          ))}
        </div>
      )}
    </section>
  )
}

function AttributeManager({ attrs, reload }) {
  return (
    <>
      <AttrSection title="Client attributes" scope="client" attrs={inScope(attrs, 'client')} reload={reload}
        hint="Offered in the dropdown when you add a field to a client. Renaming one changes it on every client that uses it." />
      <AttrSection title="Product attributes" scope="product" attrs={inScope(attrs, 'product')} reload={reload}
        hint="Offered in the dropdown when you add a field to a product. Renaming one changes it on every product that uses it." />
    </>
  )
}

/* ---------- pages ---------- */
function Clients({ open, openProduct }) {
  const [state, setState] = useState(EMPTY)
  const [options, setOptions] = useState({ clients: [], product_names: [], client_fields: [], product_fields: [] })
  const [res, setRes] = useState({ mode: 'clients', total: 0, clients: [], products: [] })
  const [bin, setBin] = useState([])
  const [attrs, setAttrs] = useState([])
  const [tick, setTick] = useState(0) // bump to run the search again (after edits and deletes)
  const [page, setPage] = useState('list') // 'list' | 'new' | 'bin' | 'attrs' | a client being edited
  const body = JSON.stringify(toBody(state))
  const loadAttrs = () => api.get('/attributes').then(setAttrs)
  const loadMeta = () => { api.get('/clients?deleted=true').then(setBin); loadAttrs() }
  const refresh = () => { setTick(t => t + 1); loadMeta() }
  useEffect(() => { loadMeta() }, [])
  useEffect(() => { api.get('/search-options').then(setOptions) }, [tick])
  useEffect(() => {  // search a moment after the user stops typing
    let live = true
    const t = setTimeout(() => api.post('/search', { ...JSON.parse(body), limit: 60, offset: 0 }).then(r => live && setRes(r)), 300)
    return () => { live = false; clearTimeout(t) }
  }, [body, tick])
  const items = res.mode === 'clients' ? res.clients : res.products
  const more = async () => {
    const r = await api.post('/search', { ...JSON.parse(body), limit: 60, offset: items.length })
    setRes({ ...r, clients: [...res.clients, ...r.clients], products: [...res.products, ...r.products] })
  }
  const back = () => { setPage('list'); refresh() }
  const noun = res.mode === 'clients' ? 'client' : 'product'
  const summary = `${res.total} ${noun}${res.total === 1 ? '' : 's'}`

  if (page === 'new') return <><PageBar title="New client" onBack={back} /><ClientForm attrs={inScope(attrs, 'client')} onSaved={back} /></>
  if (typeof page === 'object') return <><PageBar title="Edit client" onBack={back} /><ClientForm initial={page} attrs={inScope(attrs, 'client')} onSaved={back} /></>
  if (page === 'attrs') return <><PageBar title="Attributes" onBack={back} /><AttributeManager attrs={attrs} reload={loadAttrs} /></>
  if (page === 'bin') return (
    <>
      <PageBar title="Recycle bin · Clients" onBack={back} />
      <BinList items={bin}
        onRestore={async c => { await api.post(`/clients/${c.id}/restore`); refresh() }}
        onErase={async c => { if (window.confirm(`Delete "${c.name}" forever? This cannot be undone.`)) { await api.del(`/clients/${c.id}/permanent`); refresh() } }} />
    </>
  )
  return (
    <>
      <div className="bar">
        <h2>Clients</h2>
        <AttributesButton onClick={() => setPage('attrs')} />
        <BinButton count={bin.length} onClick={() => setPage('bin')} />
        <button className="primary" onClick={() => setPage('new')}>+ New client</button>
      </div>
      <SearchPanel state={state} set={setState} options={options} summary={summary} />
      <div className="grid">
        {res.mode === 'clients' && res.clients.map(c => (
          <Tile key={c.id} title={c.name} sub={details(c) || 'No details'} onOpen={() => open(c)} onEdit={() => setPage(c)}
            onTrash={async () => { if (window.confirm(`Move "${c.name}" to the recycle bin? You can restore it later.`)) { await api.del('/clients/' + c.id); refresh() } }} />
        ))}
        {res.mode === 'products' && res.products.map(p => (
          <div className="tile" key={p.id}>
            <button className="tile-main" onClick={() => openProduct(p.client, p)}>
              <b>{p.name}</b>
              <span><span className="chip-client">{p.client.name}</span> <span className="muted">{details(p)}</span></span>
            </button>
          </div>
        ))}
        {!items.length && <p className="muted">{res.mode === 'clients' ? 'No clients found.' : 'No products found.'}</p>}
      </div>
      {items.length < res.total && <button className="ghost more" onClick={more}>Load more ({res.total - items.length} left)</button>}
    </>
  )
}

function Products({ client, open, back, onClient }) {
  const [state, setState] = useState(EMPTY)
  const [res, setRes] = useState({ total: 0, products: [] })
  const [options, setOptions] = useState({ clients: [], product_names: [], client_fields: [], product_fields: [] })
  const [bin, setBin] = useState([])
  const [attrs, setAttrs] = useState([])
  const [tick, setTick] = useState(0) // bump to run the search again (after edits and deletes)
  const [page, setPage] = useState('list') // 'list' | 'new' | 'bin' | 'attrs' | 'client' | a product being edited
  const base = `/clients/${client.id}/products`
  const loadAttrs = () => api.get('/attributes').then(setAttrs)
  const loadBin = () => api.get(`${base}?deleted=true`).then(setBin)
  const refresh = () => { setTick(t => t + 1); loadBin() }
  // always this client's products; the text is matched on the products (names, details, saved sheets)
  const body = JSON.stringify({ ...toBody(state), clients: [client.id], inside: true, products_only: true })
  useEffect(() => { loadAttrs(); loadBin() }, [])
  useEffect(() => { api.get('/search-options?client_id=' + client.id).then(setOptions) }, [tick])
  useEffect(() => {
    let live = true
    const t = setTimeout(() => api.post('/search', { ...JSON.parse(body), limit: 60, offset: 0 }).then(r => live && setRes(r)), 300)
    return () => { live = false; clearTimeout(t) }
  }, [body, tick])
  const more = async () => {
    const r = await api.post('/search', { ...JSON.parse(body), limit: 60, offset: res.products.length })
    setRes({ ...r, products: [...res.products, ...r.products] })
  }
  const toList = () => { setPage('list'); refresh(); loadAttrs() }
  const summary = `${res.total} product${res.total === 1 ? '' : 's'}`
  const productAttrs = inScope(attrs, 'product')

  if (page === 'new') return <><PageBar title="New product" onBack={toList} /><ProductForm initial={{ client_id: client.id }} attrs={productAttrs} onSaved={p => open(p)} /></>
  if (page === 'client') return <><PageBar title="Edit client" onBack={toList} /><ClientForm initial={client} attrs={inScope(attrs, 'client')} onSaved={c => { onClient(c); toList() }} /></>
  if (page === 'attrs') return <><PageBar title="Attributes" onBack={toList} /><AttributeManager attrs={attrs} reload={loadAttrs} /></>
  if (page === 'bin') return (
    <>
      <PageBar title={`Recycle bin · ${client.name}`} onBack={toList} />
      <BinList items={bin}
        onRestore={async p => { await api.post(`/products/${p.id}/restore`); refresh() }}
        onErase={async p => { if (window.confirm(`Delete "${p.name}" forever? This cannot be undone.`)) { await api.del(`/products/${p.id}/permanent`); refresh() } }} />
    </>
  )
  if (typeof page === 'object') return <><PageBar title="Edit product" onBack={toList} /><ProductForm initial={page} attrs={productAttrs} onSaved={toList} /></>
  return (
    <>
      <div className="bar">
        <button className="link" onClick={back}>← Back</button>
        <h2>{client.name}</h2>
        <IconBtn title="Edit client" onClick={() => setPage('client')}><Pencil /></IconBtn>
        <span className="grow" />
        <AttributesButton onClick={() => setPage('attrs')} />
        <BinButton count={bin.length} onClick={() => setPage('bin')} />
        <button className="primary" onClick={() => setPage('new')}>+ New product</button>
      </div>
      {Object.keys(client.extra || {}).length > 0 && <p className="muted">{details(client)}</p>}
      <SearchPanel mode="client" clientId={client.id} state={state} set={setState} options={options} summary={summary} />
      <div className="grid">
        {res.products.map(p => (
          <Tile key={p.id} title={p.name} sub={details(p)} onOpen={() => open(p)} onEdit={() => setPage(p)}
            onTrash={async () => { if (window.confirm(`Move "${p.name}" to the recycle bin? You can restore it later.`)) { await api.del('/products/' + p.id); refresh() } }} />
        ))}
        {!res.products.length && <p className="muted">No products found.</p>}
      </div>
      {res.products.length < res.total && <button className="ghost more" onClick={more}>Load more ({res.total - res.products.length} left)</button>}
    </>
  )
}

export default function App() {
  const [authed, setAuthed] = useState(hasToken())
  const [view, setView] = useState({ page: 'clients' })
  const [backend, setBackend] = useState('checking') // 'checking' | 'ok' | 'old' | 'down'
  useEffect(() => {
    fetch('/api/version')
      .then(r => (r.ok ? r.json() : null))
      .then(v => setBackend(v && v.version >= EXPECTED_API ? 'ok' : 'old'))
      .catch(() => setBackend('down'))
  }, [])
  if (!authed) return <><Banner status={backend} /><Login onDone={() => setAuthed(true)} /></>
  const crumbs = [<button key="c" className="link" onClick={() => setView({ page: 'clients' })}>Clients</button>]
  if (view.client) crumbs.push(<button key="p" className="link" onClick={() => setView({ page: 'client', client: view.client })}>{view.client.name}</button>)
  if (view.product) crumbs.push(<span key="s">{view.product.name}</span>)
  return (
    <div className="shell">
      <Banner status={backend} />
      <header>
        <div className="brand"><span className="logo sm">P</span>Peejay Industries</div>
        <nav>{crumbs.map((c, i) => <span key={i}>{i > 0 && ' / '}{c}</span>)}</nav>
        <button className="link" onClick={() => { setToken(''); setAuthed(false) }}>Sign out</button>
      </header>
      <main>
        {view.page === 'clients' && <Clients open={client => setView({ page: 'client', client })} openProduct={(client, product) => setView({ page: 'sheet', client, product })} />}
        {view.page === 'client' && (
          <Products client={view.client} back={() => setView({ page: 'clients' })}
            onClient={client => setView({ ...view, client })}
            open={product => setView({ page: 'sheet', client: view.client, product })} />
        )}
        {view.page === 'sheet' && (
          <Sheet key={view.product.id} product={view.product} client={view.client}
            onRenamed={product => setView(v => ({ ...v, product }))}
            onBack={() => setView({ page: 'client', client: view.client })} />
        )}
      </main>
    </div>
  )
}
