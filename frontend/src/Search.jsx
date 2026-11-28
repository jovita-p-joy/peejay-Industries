import { useEffect, useRef, useState } from 'react'
import { api } from './api'
import { IconBtn, Plus, Magnifier } from './icons.jsx'

export const EMPTY = { q: '', inside: false, clients: [], name: '', attrs: [], sort: 'asc' }

export const isActive = s => !!(s.q || s.inside || s.clients.length || s.name || s.attrs.some(a => a.key))

// what the server needs; an attribute is chosen as "client|region" or "product|colour"
export const toBody = s => ({
  q: s.q, inside: s.inside, clients: s.clients, name: s.name, sort: s.sort,
  attrs: s.attrs.filter(a => a.key).map(a => {
    const [scope, ...n] = a.key.split('|')
    return { scope, name: n.join('|'), value: a.value }
  }),
})

/* "All clients", or tick them one by one */
function ClientPicker({ clients, selected, onChange }) {
  const [open, setOpen] = useState(false)
  const [q, setQ] = useState('')
  const box = useRef(null)
  useEffect(() => {
    const close = e => { if (box.current && !box.current.contains(e.target)) setOpen(false) }
    document.addEventListener('mousedown', close)
    return () => document.removeEventListener('mousedown', close)
  }, [])
  const shown = clients.filter(c => c.name.toLowerCase().includes(q.toLowerCase()))
  const label = !selected.length ? 'All clients'
    : selected.length === 1 ? (clients.find(c => c.id === selected[0])?.name || '1 client')
    : `${selected.length} clients`
  const toggle = id => onChange(selected.includes(id) ? selected.filter(x => x !== id) : [...selected, id])
  return (
    <div className="picker" ref={box}>
      <button type="button" className="picker-btn" aria-expanded={open} onClick={() => setOpen(!open)}>
        <span>{label}</span><span className="chev">▾</span>
      </button>
      {open && (
        <div className="picker-pop">
          <input autoFocus placeholder="Find a client…" value={q} onChange={e => setQ(e.target.value)} />
          <label className="opt"><input type="checkbox" checked={!selected.length} onChange={() => onChange([])} /> All clients</label>
          <div className="opt-list">
            {shown.map(c => (
              <label className="opt" key={c.id}>
                <input type="checkbox" checked={selected.includes(c.id)} onChange={() => toggle(c.id)} /> {c.name}
              </label>
            ))}
            {!shown.length && <p className="muted hint">No clients match.</p>}
          </div>
        </div>
      )}
    </div>
  )
}

export function SearchPanel({ state, set, options, summary, mode = 'all', clientId = 0 }) {
  const inClient = mode === 'client' // inside one client: no client picker, no "inside" switch
  const [vals, setVals] = useState({}) // values already used for each attribute, offered as suggestions
  const patch = p => set({ ...state, ...p })
  const setAttr = (i, p) => patch({ attrs: state.attrs.map((a, j) => j === i ? { ...a, ...p } : a) })
  const pick = (i, key) => {
    setAttr(i, { key, value: '' })
    if (key && !vals[key]) {
      const [scope, ...n] = key.split('|')
      api.get(`/field-values?name=${encodeURIComponent(n.join('|'))}&scope=${scope}${clientId ? '&client_id=' + clientId : ''}`).then(v => setVals(x => ({ ...x, [key]: v })))
    }
  }
  const keys = [...new Set(state.attrs.map(a => a.key).filter(Boolean))]
  return (
    <section className="card search-panel">
      <div className="sp-main">
        <div className="sp-input">
          <Magnifier />
          <input className="sp-big" placeholder="Search anything…" value={state.q} onChange={e => patch({ q: e.target.value })} />
        </div>
        {!inClient && (
          <label className="switch">
            <input type="checkbox" checked={state.inside} onChange={e => patch({ inside: e.target.checked })} />
            <span className="track" /> Search inside
          </label>
        )}
      </div>
      {inClient && <p className="hint tight">Searches the names, details and saved sheets of this client’s products. Every word you type must match.</p>}
      {!inClient && state.inside && <p className="hint tight">Looking inside every client’s products and saved sheets. Every word you type must match.</p>}

      <div className="sp-filters">
        {!inClient && (
          <div className="field">
            <span className="label">Client</span>
            <ClientPicker clients={options.clients} selected={state.clients} onChange={clients => patch({ clients })} />
          </div>
        )}
        <div className="field">
          <span className="label">Product name</span>
          <input list="sp-names" placeholder="e.g. transformer" value={state.name} onChange={e => patch({ name: e.target.value })} />
          <datalist id="sp-names">{options.product_names.map(n => <option key={n} value={n} />)}</datalist>
        </div>
      </div>

      {keys.map(k => <datalist key={k} id={'vals-' + k.replace(/\W/g, '_')}>{(vals[k] || []).map(v => <option key={v} value={v} />)}</datalist>)}
      {state.attrs.map((a, i) => (
        <div className="attr-filter" key={i}>
          <select aria-label="Field" value={a.key} onChange={e => pick(i, e.target.value)}>
            <option value="">Choose a field…</option>
            {!inClient && options.client_fields.length > 0 && (
              <optgroup label="Client fields">{options.client_fields.map(f => <option key={f} value={'client|' + f}>{f}</option>)}</optgroup>
            )}
            {options.product_fields.length > 0 && (
              <optgroup label="Product fields">{options.product_fields.map(f => <option key={f} value={'product|' + f}>{f}</option>)}</optgroup>
            )}
          </select>
          <input aria-label="Field value" placeholder="Value" list={'vals-' + (a.key || '').replace(/\W/g, '_')} value={a.value} onChange={e => setAttr(i, { value: e.target.value })} />
          <IconBtn title="Remove this filter" onClick={() => patch({ attrs: state.attrs.filter((_, j) => j !== i) })}>×</IconBtn>
        </div>
      ))}
      <div>
        <button type="button" className="add-filter" onClick={() => patch({ attrs: [...state.attrs, { key: '', value: '' }] })}><Plus /> Add field filter</button>
      </div>

      <div className="sp-foot">
        <span className="muted grow">{summary}</span>
        <label className="sort">Sort
          <select value={state.sort} onChange={e => patch({ sort: e.target.value })}>
            <option value="asc">A → Z</option>
            <option value="desc">Z → A</option>
          </select>
        </label>
        {isActive(state) && <button type="button" className="link" onClick={() => set(EMPTY)}>Clear all</button>}
      </div>
    </section>
  )
}
