import { useEffect, useState } from 'react'
import { api } from './api'
import { Trash, Pencil, IconBtn } from './icons.jsx'

const blankW = () => ({ items: [], weight: '', nos: '' })
const blankC = () => ({ item: '', nos: '1', rate: '' })
const newTable = () => ({
  id: Date.now(), title: 'New table', cols: ['Column 1', 'Column 2', 'Column 3'],
  rows: [['', '', ''], ['', '', ''], ['', '', '']],
})
const STANDARD = ['Bobbin', 'Clamp', 'Nut bolt', 'Varnish, papper, sleeve', 'Wire', 'Ferrule',
  'Pan type aluminium connector', 'P & F', 'Labour', 'Margin']
const HEADS = {
  t1: ['Item', 'Weight (kg)', 'Nos', 'Single item'],
  t2: ['Item', 'Single value', 'Type a value (only if needed)', 'How we got it'],
  t3: ['Item', 'Actual', 'Nos', 'Wastage', 'Calculating', 'Rate', 'Total'],
  t4: ['Item', 'Nos', 'Rate', 'Amount'],
}
const fresh = () => ({
  headings: {}, weights: Array.from({ length: 5 }, blankW), manual: {}, rates: [],
  costs: Array.from({ length: 5 }, blankC), custom: [], hidden: [], extra_lines: [], note: '', selling_price: '',
})

/* ---------- editing pieces ---------- */

// custom headings the user typed, falling back to the defaults for any column they haven't renamed
const headings = (data, k) => HEADS[k].map((d, i) => (data.headings[k] || [])[i] ?? d)

function Head({ data, set, k, del }) {
  const cur = headings(data, k)
  return (
    <tr>
      {cur.map((h, i) => (
        <th key={i}>
          <input className="th" value={h} onChange={e => {
            const next = [...cur]; next[i] = e.target.value
            set({ ...data, headings: { ...data.headings, [k]: next } })
          }} />
        </th>
      ))}
      {del && <th className="x-col" />}
    </tr>
  )
}

const X = ({ onClick }) => <button className="x" title="Delete row" onClick={onClick}>×</button>

// Type an item and press Enter (or comma) to add it as a chip: no "+" typing needed.
function Chips({ value, onChange }) {
  const [text, setText] = useState('')
  const add = () => {
    const t = text.trim()
    if (t && !value.some(v => v.toLowerCase() === t.toLowerCase())) onChange([...value, t])
    setText('')
  }
  return (
    <div className="chips">
      {value.map(v => <span key={v} className="chip">{v}<button onClick={() => onChange(value.filter(x => x !== v))}>×</button></span>)}
      <input list="item-names" value={text} placeholder={value.length ? '' : 'Add item…'}
        onChange={e => setText(e.target.value)} onBlur={add}
        onKeyDown={e => {
          if (e.key === 'Enter' || e.key === ',') { e.preventDefault(); add() }
          if (e.key === 'Backspace' && !text && value.length) onChange(value.slice(0, -1))
        }} />
    </div>
  )
}

const Cell = ({ value, onChange, ph, cls }) => (
  <input className={'cell ' + (cls || '')} inputMode="decimal" value={value} placeholder={ph} onChange={e => onChange(e.target.value)} />
)

// A table the user designs themselves: no calculations.
function Custom({ t, onChange, onRemove }) {
  const setCell = (r, c, v) => onChange({ ...t, rows: t.rows.map((row, i) => i === r ? row.map((x, j) => j === c ? v : x) : row) })
  const setCol = (c, v) => onChange({ ...t, cols: t.cols.map((x, j) => j === c ? v : x) })
  const delCol = c => onChange({ ...t, cols: t.cols.filter((_, j) => j !== c), rows: t.rows.map(r => r.filter((_, j) => j !== c)) })
  return (
    <section className="card">
      <div className="row">
        <input className="cell title" value={t.title} onChange={e => onChange({ ...t, title: e.target.value })} />
        <button className="link danger" onClick={() => window.confirm('Delete this table?') && onRemove()}>Delete table</button>
      </div>
      <table>
        <thead>
          <tr>
            {t.cols.map((c, j) => (
              <th key={j}><div className="row tight">
                <input className="th" value={c} onChange={e => setCol(j, e.target.value)} />
                {t.cols.length > 1 && <button className="x" title="Delete column" onClick={() => delCol(j)}>×</button>}
              </div></th>
            ))}
            <th className="x-col" />
          </tr>
        </thead>
        <tbody>
          {t.rows.map((row, i) => (
            <tr key={i}>
              {row.map((v, j) => <td key={j}><input className="cell" value={v} onChange={e => setCell(i, j, e.target.value)} /></td>)}
              <td className="x-col"><X onClick={() => onChange({ ...t, rows: t.rows.filter((_, k) => k !== i) })} /></td>
            </tr>
          ))}
        </tbody>
      </table>
      <div className="row">
        <button className="link" onClick={() => onChange({ ...t, rows: [...t.rows, t.cols.map(() => '')] })}>+ Add row</button>
        <button className="link" onClick={() => onChange({ ...t, cols: [...t.cols, 'New column'], rows: t.rows.map(r => [...r, '']) })}>+ Add column</button>
      </div>
    </section>
  )
}

/* ---------- read-only view (opened by default for saved products; this is what gets printed) ---------- */

function ViewTable({ title, heads, rows, text = [0] }) {
  if (!rows.length) return null
  const cls = i => (text.includes(i) ? '' : 'num')
  return (
    <section className="card">
      {title && <h3>{title}</h3>}
      <table className="view">
        <thead><tr>{heads.map((h, i) => <th key={i} className={cls(i)}>{h}</th>)}</tr></thead>
        <tbody>{rows.map((r, i) => <tr key={i}>{r.map((c, j) => <td key={j} className={cls(j)}>{c}</td>)}</tr>)}</tbody>
      </table>
    </section>
  )
}

function View({ data, calc }) {
  const h = k => headings(data, k)
  const t1 = data.weights.map((r, i) => [r.items.join(' + '), r.weight, r.nos, calc?.single_weights[i] ?? '']).filter(r => r[0] || r[1])
  const t2 = Object.entries(calc?.items || {}).map(([n, v]) => [n, v, (calc?.explain?.[n] || []).slice(-1)[0] || ''])
  const t3 = data.rates.map((r, i) => { const c = calc?.rate_rows[i]; return [r.item, c?.actual ?? '', r.nos, r.wastage, c?.calculating ?? '', r.rate, c?.total ?? ''] })
    .filter(r => r[0] && (r[6] !== '' || r[1] !== ''))
  const t4 = data.costs.map((r, i) => [r.item, r.nos, r.rate, calc?.cost_rows[i]?.amount ?? '']).filter(r => r[0] && (r[2] || r[3]))
  return (
    <>
      {data.note && <section className="card note-view"><span className="label">Note</span><p>{data.note}</p></section>}
      <ViewTable title="Weights" heads={h('t1')} rows={t1} />
      <ViewTable title="Single item values" heads={[h('t2')[0], h('t2')[1], h('t2')[3]]} rows={t2} text={[0, 2]} />
      <ViewTable title="Rate calculation" heads={h('t3')} rows={t3} />
      <ViewTable title="Other costs" heads={h('t4')} rows={t4} />
      {data.custom.map(t => (
        <ViewTable key={t.id} title={t.title} heads={t.cols} rows={t.rows.filter(r => r.some(x => x !== ''))} />
      ))}
      <Totals data={data} calc={calc} />
    </>
  )
}

function Summary({ total, selling, onSelling }) {
  return (
    <div className="summary">
      <div className="stat"><label>Total</label><div className="val">{total}</div></div>
      <div className="stat"><label>Selling price</label>
        {onSelling
          ? <input className="val" inputMode="decimal" value={selling} onChange={e => onSelling(e.target.value)} />
          : <div className="val strong">{selling || '—'}</div>}
      </div>
    </div>
  )
}

// 5 · Total: every amount from Table 3 and Table 4, editable, plus any extra lines the user adds
function Totals({ data, calc, set }) {
  const edit = !!set
  const lines = calc?.total_lines ?? []
  const valueOf = l => (l.from === 'rate' ? data.rates[l.index]?.total_override
    : l.from === 'cost' ? data.costs[l.index]?.amount_override : data.extra_lines[l.index]?.amount) ?? ''
  const setLine = (l, v) => {
    if (l.from === 'rate') set({ ...data, rates: data.rates.map((r, i) => i === l.index ? { ...r, total_override: v } : r) })
    else if (l.from === 'cost') set({ ...data, costs: data.costs.map((r, i) => i === l.index ? { ...r, amount_override: v } : r) })
    else set({ ...data, extra_lines: data.extra_lines.map((r, i) => i === l.index ? { ...r, amount: v } : r) })
  }
  return (
    <section className="card">
      <h3>5 · Total</h3>
      {edit ? (
        <>
          <table>
            <thead><tr><th><span className="th static">Name</span></th><th><span className="th static">Amount</span></th><th className="x-col" /></tr></thead>
            <tbody>
              {lines.map(l => (
                <tr key={l.from + l.index}>
                  <td>{l.from === 'extra'
                    ? <input className="cell" placeholder="Name, e.g. Packing" value={data.extra_lines[l.index].name}
                        onChange={e => set({ ...data, extra_lines: data.extra_lines.map((r, i) => i === l.index ? { ...r, name: e.target.value } : r) })} />
                    : <span className="line-name">{l.name}</span>}</td>
                  <td><Cell value={valueOf(l)} ph={l.computed ?? ''} cls={l.from !== 'extra' && valueOf(l) !== '' ? 'pinned' : ''} onChange={v => setLine(l, v)} /></td>
                  <td className="x-col">{l.from === 'extra' && <X onClick={() => set({ ...data, extra_lines: data.extra_lines.filter((_, i) => i !== l.index) })} />}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <button className="link" onClick={() => set({ ...data, extra_lines: [...data.extra_lines, { name: '', amount: '' }] })}>+ Add line</button>
          <p className="hint">Amounts come from Tables 3 and 4. Typing in an amount changes only this total, not those tables. Use a minus sign to subtract (for example a round off).</p>
        </>
      ) : (
        <table className="view">
          <thead><tr><th>Name</th><th className="num">Amount</th></tr></thead>
          <tbody>{lines.map(l => <tr key={l.from + l.index}><td>{l.name || '—'}</td><td className="num">{l.amount ?? ''}</td></tr>)}</tbody>
        </table>
      )}
      <Summary total={calc?.grand_total ?? '0'} selling={data.selling_price} onSelling={edit ? v => set({ ...data, selling_price: v }) : null} />
    </section>
  )
}

/* ---------- the page ---------- */

export default function Sheet({ product, client, onBack, onRenamed }) {
  const [name, setName] = useState(product.name)
  const [renaming, setRenaming] = useState(false)
  const [draft, setDraft] = useState('')
  const [mode, setMode] = useState(null) // 'view' | 'edit'
  const [data, setData] = useState(fresh())
  const [calc, setCalc] = useState(null)
  const [status, setStatus] = useState('')

  const load = () => api.get('/products/' + product.id).then(p => {
    if (p.data && p.data.weights) { setData({ ...fresh(), ...p.data }); setCalc(p.computed); setMode('view') }
    else { setData(fresh()); setMode('edit') }
  })
  useEffect(() => { load() }, [product.id])

  // live calculation while editing, a moment after the user stops typing
  useEffect(() => {
    if (mode !== 'edit') return
    const t = setTimeout(() => api.post('/calculate', data).then(setCalc).catch(() => {}), 250)
    return () => clearTimeout(t)
  }, [data, mode])

  // every item found in Table 2 gets its own row in Table 3 (unless the user deleted it)
  useEffect(() => {
    if (mode !== 'edit' || !calc) return
    const skip = new Set([...data.rates.map(r => r.item.toLowerCase()), ...data.hidden])
    const add = Object.keys(calc.items).filter(n => !skip.has(n))
    if (add.length) setData(d => ({ ...d, rates: [...d.rates, ...add.map(n => ({ item: n, actual: '', nos: '1', wastage: '', rate: '' }))] }))
  }, [calc])

  const set = setData
  const upd = (key, i, patch) => set({ ...data, [key]: data[key].map((r, j) => j === i ? { ...r, ...patch } : r) })
  const drop = (key, i) => set({ ...data, [key]: data[key].filter((_, j) => j !== i) })
  const dropRate = i => set({ ...data, rates: data.rates.filter((_, j) => j !== i), hidden: [...data.hidden, data.rates[i].item.toLowerCase()] })
  const names = [...new Set([...data.weights.flatMap(w => w.items), ...Object.keys(calc?.items || {})])]

  const save = async () => {
    setStatus('Saving…')
    try {
      const r = await api.post(`/products/${product.id}/versions`, { label: new Date().toLocaleString(), data })
      setCalc(r.computed); setMode('view'); setStatus('')
    } catch (x) { setStatus(x.message) }
  }
  const remove = async () => {
    if (!window.confirm(`Move "${name}" to the recycle bin? You can restore it later.`)) return
    await api.del('/products/' + product.id); onBack()
  }
  const rename = async () => {
    if (!draft.trim()) return
    const p = await api.put('/products/' + product.id, { name: draft })
    setName(p.name); onRenamed && onRenamed(p); setRenaming(false)
  }

  if (!mode) return <p className="muted">Loading…</p>

  const top = (
    <div className="bar noprint">
      <button className="link" onClick={onBack}>← Back</button>
      {renaming ? (
        <div className="row grow">
          <input autoFocus value={draft} onChange={e => setDraft(e.target.value)} onKeyDown={e => e.key === 'Enter' && rename()} />
          <button className="primary" onClick={rename}>Save name</button>
          <button className="ghost" onClick={() => setRenaming(false)}>Cancel</button>
        </div>
      ) : (
        <>
          <h2>{name}</h2>
          <IconBtn title="Rename" onClick={() => { setDraft(name); setRenaming(true) }}><Pencil /></IconBtn>
          <span className="muted">{status}</span>
          <IconBtn title="Move to recycle bin" danger onClick={remove}><Trash /></IconBtn>
        </>
      )}
      {mode === 'view' ? (
        <>
          <button className="ghost" onClick={() => window.print()}>Print / PDF</button>
          <button className="primary" onClick={() => setMode('edit')}>Edit</button>
        </>
      ) : (
        <>
          <button className="ghost" onClick={() => load()}>Cancel</button>
          <button className="primary" onClick={save}>Save</button>
        </>
      )}
    </div>
  )
  const printHead = <div className="printhead"><h2>{name}</h2><span>{client.name} · {new Date().toLocaleDateString()}</span></div>

  if (mode === 'view') return <>{top}{printHead}<View data={data} calc={calc} /></>

  return (
    <>
      {top}
      <datalist id="item-names">{names.map(n => <option key={n} value={n} />)}</datalist>

      <section className="card note-card">
        <label className="label" htmlFor="note">Note</label>
        <textarea id="note" rows={2} placeholder="Write a note about this product…" value={data.note} onChange={e => set({ ...data, note: e.target.value })} />
      </section>

      <section className="card">
        <h3>1 · Weights</h3>
        <table>
          <thead><Head data={data} set={set} k="t1" del /></thead>
          <tbody>
            {data.weights.map((r, i) => (
              <tr key={i}>
                <td><Chips value={r.items} onChange={items => upd('weights', i, { items })} /></td>
                <td><Cell value={r.weight} onChange={weight => upd('weights', i, { weight })} /></td>
                <td><Cell value={r.nos} onChange={nos => upd('weights', i, { nos })} /></td>
                <td className="calc">{calc?.single_weights[i] ?? ''}</td>
                <td className="x-col"><X onClick={() => drop('weights', i)} /></td>
              </tr>
            ))}
          </tbody>
        </table>
        <button className="link" onClick={() => set({ ...data, weights: [...data.weights, blankW()] })}>+ Add row</button>
      </section>

      <section className="card">
        <h3>2 · Single item values</h3>
        {calc && !Object.keys(calc.items).length && !calc.unresolved.length && <p className="muted">Fill in Table 1 and the values appear here.</p>}
        <table>
          <thead><Head data={data} set={set} k="t2" /></thead>
          <tbody>
            {calc && Object.entries(calc.items).map(([n, v]) => (
              <tr key={n}>
                <td>{n}</td><td className="calc">{v}</td>
                <td><Cell value={data.manual[n] ?? ''} ph="auto" cls={data.manual[n] ? 'pinned' : ''}
                  onChange={v => set({ ...data, manual: { ...data.manual, [n]: v } })} /></td>
                <td className="how">
                  {(calc.explain?.[n] || []).length > 0 && (
                    <details><summary>How?</summary><ol>{calc.explain[n].map((t, i) => <li key={i}>{t}</li>)}</ol></details>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        {calc?.unresolved.map((u, i) => (
          <div key={i} className="note">
            <p>{u.hint} <b>Together: {u.value}</b></p>
            <div className="pair">
              {u.items.map(n => (
                <label key={n}>{n}<Cell value={data.manual[n] ?? ''} ph="type value" onChange={v => set({ ...data, manual: { ...data.manual, [n]: v } })} /></label>
              ))}
            </div>
          </div>
        ))}
        {calc?.warnings.map((w, i) => <p key={i} className="err">{w}</p>)}
      </section>

      <section className="card">
        <h3>3 · Rate calculation</h3>
        <table>
          <thead><Head data={data} set={set} k="t3" del /></thead>
          <tbody>
            {data.rates.map((r, i) => {
              const c = calc?.rate_rows[i]
              return (
                <tr key={i}>
                  <td><input className="cell" value={r.item} onChange={e => upd('rates', i, { item: e.target.value })} /></td>
                  <td><Cell value={r.actual} ph={c?.actual ?? ''} cls={r.actual ? 'pinned' : ''} onChange={actual => upd('rates', i, { actual })} /></td>
                  <td><Cell value={r.nos} onChange={nos => upd('rates', i, { nos })} /></td>
                  <td><Cell value={r.wastage} ph="1.03" onChange={wastage => upd('rates', i, { wastage })} /></td>
                  <td className="calc">{c?.calculating ?? ''}</td>
                  <td><Cell value={r.rate} onChange={rate => upd('rates', i, { rate })} /></td>
                  <td className="calc">{c?.total ?? ''}</td>
                  <td className="x-col"><X onClick={() => dropRate(i)} /></td>
                </tr>
              )
            })}
          </tbody>
        </table>
        <button className="link" onClick={() => set({ ...data, rates: [...data.rates, { item: '', nos: '1', actual: '', wastage: '', rate: '' }] })}>+ Add row</button>
        <p className="hint">Typing in “Actual” changes only that row. Clear it to follow Table 2 again.</p>
      </section>

      <section className="card">
        <h3>4 · Other costs</h3>
        <table>
          <thead><Head data={data} set={set} k="t4" del /></thead>
          <tbody>
            {data.costs.map((r, i) => (
              <tr key={i}>
                <td><input className="cell" value={r.item} onChange={e => upd('costs', i, { item: e.target.value })} /></td>
                <td><input className="cell" list="nos-choices" value={r.nos} onChange={e => upd('costs', i, { nos: e.target.value })} /></td>
                <td><Cell value={r.rate} onChange={rate => upd('costs', i, { rate })} /></td>
                <td className="calc">{calc?.cost_rows[i]?.amount ?? ''}</td>
                <td className="x-col"><X onClick={() => drop('costs', i)} /></td>
              </tr>
            ))}
          </tbody>
        </table>
        <datalist id="nos-choices">{[1, 2, 3, 4, 5, 6].map(n => <option key={n} value={n} />)}</datalist>
        <div className="row">
          <button className="link" onClick={() => set({ ...data, costs: [...data.costs, blankC()] })}>+ Add row</button>
          <button className="link" onClick={() => set({ ...data, costs: [...data.costs.filter(c => c.item || c.rate), ...STANDARD.filter(s => !data.costs.some(c => c.item === s)).map(s => ({ item: s, nos: '1', rate: '' }))] })}>Fill usual items</button>
        </div>
      </section>

      {data.custom.map((t, i) => (
        <Custom key={t.id} t={t}
          onChange={nt => set({ ...data, custom: data.custom.map((x, j) => j === i ? nt : x) })}
          onRemove={() => set({ ...data, custom: data.custom.filter((_, j) => j !== i) })} />
      ))}
      <button className="dashed" onClick={() => set({ ...data, custom: [...data.custom, newTable()] })}>+ Add table</button>

      <Totals data={data} calc={calc} set={set} />
    </>
  )
}
