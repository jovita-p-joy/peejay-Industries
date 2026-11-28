import { describe, it, expect, beforeAll } from 'vitest'
import { render, screen, waitFor, within, cleanup } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

// These tests click through the real screens against a real backend started by scripts/run_e2e.py (a throw-away database).
const BASE = 'http://127.0.0.1:8000'
const realFetch = globalThis.fetch
globalThis.fetch = (u, o) => realFetch(BASE + String(u).replace(/^\/api/, ''), o)

const post = async (path, body, token) => (await fetch('/api' + path, {
  method: 'POST', headers: { 'Content-Type': 'application/json', ...(token ? { Authorization: 'Bearer ' + token } : {}) }, body: JSON.stringify(body),
})).json()

let App
beforeAll(async () => {
  const { token } = await post('/login', { password: 'admin' })
  localStorage.setItem('pj_token', token)
  const e = (await post('/clients', { name: 'Alpha', extra: { date: '2026-10-23', region: 'south' } }, token)).id
  const g = (await post('/clients', { name: 'Beta', extra: { region: 'north' } }, token)).id
  const t45 = (await post(`/clients/${e}/products`, { name: 'Transformer 45', extra: { colour: 'red' } }, token)).id
  await post(`/clients/${e}/products`, { name: 'Coil 12' }, token)
  await post(`/clients/${g}/products`, { name: 'Transformer 16', extra: { colour: 'blue' } }, token)
  await post(`/products/${t45}/versions`, { data: { weights: [{ items: ['Bobbin', 'Pri', 'Scy'], weight: '1', nos: '1' }], rates: [], costs: [], custom: [], hidden: [], extra_lines: [], note: '', headings: {}, manual: {} } }, token)
  App = (await import('../src/App.jsx')).default
})

const names = () => [...document.querySelectorAll('.tile-main b')].map(n => n.textContent)

describe('front-page search', () => {
  it('lists clients, searches by detail, sorts, switches to products inside, filters, opens a product', async () => {
    const user = userEvent.setup()
    render(<App />)
    await waitFor(() => expect(names()).toEqual(['Alpha', 'Beta']))

    await user.type(screen.getByPlaceholderText('Search anything…'), 'south')          // clients: name or details
    await waitFor(() => expect(names()).toEqual(['Alpha']))
    expect(screen.getByText('1 client')).toBeTruthy()
    await user.click(screen.getByText('Clear all'))
    await waitFor(() => expect(names()).toEqual(['Alpha', 'Beta']))

    await user.selectOptions(screen.getByDisplayValue('A → Z'), 'desc')                // sort Z -> A
    await waitFor(() => expect(names()).toEqual(['Beta', 'Alpha']))
    await user.selectOptions(screen.getByDisplayValue('Z → A'), 'asc')

    await user.click(screen.getByLabelText('Search inside'))                            // inside the saved sheets, every word must match
    await user.type(screen.getByPlaceholderText('Search anything…'), 'bobbin scy')
    await waitFor(() => expect(names()).toEqual(['Transformer 45']))
    expect(screen.getByText('1 product')).toBeTruthy()
    await user.clear(screen.getByPlaceholderText('Search anything…'))
    await user.type(screen.getByPlaceholderText('Search anything…'), 'bobbin zzz')
    await waitFor(() => expect(screen.getByText('No products found.')).toBeTruthy())
    await user.click(screen.getByText('Clear all'))

    await user.type(screen.getByPlaceholderText('e.g. transformer'), 'transformer')    // product name + client picker
    await waitFor(() => expect(names()).toEqual(['Transformer 16', 'Transformer 45']))
    await user.click(screen.getByText('All clients'))
    const pop = screen.getByPlaceholderText('Find a client…').closest('.picker-pop')
    await user.click(within(pop).getByLabelText('Beta'))
    await waitFor(() => expect(names()).toEqual(['Transformer 16']))
    expect(document.querySelector('.picker-btn').textContent).toContain('Beta')
    await user.click(within(pop).getByLabelText('All clients'))
    await waitFor(() => expect(names()).toEqual(['Transformer 16', 'Transformer 45']))
    await user.click(screen.getByText('Product name'))                                  // clicking away closes the picker
    await waitFor(() => expect(screen.queryByPlaceholderText('Find a client…')).toBeNull())

    await user.click(screen.getByText('Add field filter'))                              // attribute filters, a client field and a product field
    await user.selectOptions(screen.getAllByLabelText('Field')[0], 'product|colour')
    await user.type(screen.getAllByLabelText('Field value')[0], 'red')
    await waitFor(() => expect(names()).toEqual(['Transformer 45']))
    await user.click(screen.getByText('Add field filter'))
    await user.selectOptions(screen.getAllByLabelText('Field')[1], 'client|region')
    await user.type(screen.getAllByLabelText('Field value')[1], 'north')
    await waitFor(() => expect(screen.getByText('No products found.')).toBeTruthy())
    await user.clear(screen.getAllByLabelText('Field value')[1])
    await user.type(screen.getAllByLabelText('Field value')[1], 'south')
    await waitFor(() => expect(names()).toEqual(['Transformer 45']))
    await user.click(screen.getAllByTitle('Remove this filter')[1])
    expect(screen.getAllByLabelText('Field').length).toBe(1)

    await user.click(screen.getByText('Transformer 45'))                                // open the product from the results
    await waitFor(() => expect(screen.getAllByRole('heading', { name: 'Transformer 45' }).length).toBeGreaterThan(0))
    expect(screen.getByText('← Back')).toBeTruthy()
    cleanup()
  })
})

describe('search inside a client', () => {
  it('searches anything, name and attributes inside one client, without a client picker', async () => {
    const user = userEvent.setup()
    render(<App />)
    await waitFor(() => expect(names()).toEqual(['Alpha', 'Beta']))
    await user.click(screen.getByText('Alpha'))
    await waitFor(() => expect(names()).toEqual(['Coil 12', 'Transformer 45']))
    expect(screen.queryByText('Search inside')).toBeNull()
    expect(screen.queryByText('Client')).toBeNull()

    const any = screen.getByPlaceholderText('Search anything…')
    await user.type(any, 'bobbin scy')
    await waitFor(() => expect(names()).toEqual(['Transformer 45']))
    await user.clear(any); await user.type(any, 'alpha')                                // the client's own name is not matched here
    await waitFor(() => expect(screen.getByText('No products found.')).toBeTruthy())
    await user.click(screen.getByText('Clear all'))
    await waitFor(() => expect(names()).toEqual(['Coil 12', 'Transformer 45']))

    await user.type(screen.getByPlaceholderText('e.g. transformer'), 'coil')
    await waitFor(() => expect(names()).toEqual(['Coil 12']))
    await user.click(screen.getByText('Clear all'))

    await user.click(screen.getByText('Add field filter'))
    const sel = screen.getByLabelText('Field')
    expect([...sel.options].some(o => o.value.startsWith('client|'))).toBe(false)       // product attributes only
    await user.selectOptions(sel, 'product|colour')
    await user.type(screen.getByLabelText('Field value'), 'red')
    await waitFor(() => expect(names()).toEqual(['Transformer 45']))
    expect(screen.getByText('1 product')).toBeTruthy()
    await user.click(screen.getByText('Clear all'))
    await waitFor(() => expect(names()).toEqual(['Coil 12', 'Transformer 45']))
    await user.selectOptions(screen.getByDisplayValue('A → Z'), 'desc')
    await waitFor(() => expect(names()).toEqual(['Transformer 45', 'Coil 12']))

    await user.click(screen.getByText('Transformer 45'))
    await waitFor(() => expect(screen.getAllByRole('heading', { name: 'Transformer 45' }).length).toBeGreaterThan(0))
    cleanup()
  })
})

describe('attributes from the front page', () => {
  it('shows client and product sections; adds, renames and deletes a product attribute', async () => {
    const user = userEvent.setup()
    window.confirm = () => true
    render(<App />)
    await waitFor(() => expect(names()).toEqual(['Alpha', 'Beta']))
    await user.click(screen.getByRole('button', { name: /Attributes/ }))
    expect(screen.getByText('← Back')).toBeTruthy()
    expect(screen.getByText('Client attributes')).toBeTruthy()
    expect(screen.getByText('Product attributes')).toBeTruthy()
    await user.type(screen.getByPlaceholderText(/New product attribute/), 'Grade')
    await user.click(screen.getAllByText('+ Add attribute')[1])
    await waitFor(() => expect(screen.getByText('Grade')).toBeTruthy())
    await user.type(screen.getByPlaceholderText(/New product attribute/), 'grade')       // the same name again: no duplicate
    await user.click(screen.getAllByText('+ Add attribute')[1])
    await waitFor(() => expect(screen.getAllByText('Grade').length).toBe(1))
    await user.click(screen.getByTitle('Rename'))
    const box = screen.getByDisplayValue('Grade')
    await user.clear(box); await user.type(box, 'Quality')
    await user.click(screen.getByText('Save'))
    await waitFor(() => expect(screen.getByText('Quality')).toBeTruthy())
    await user.click(screen.getByTitle('Remove from dropdown'))
    await waitFor(() => expect(screen.queryByText('Quality')).toBeNull())
    await user.click(screen.getByText('← Back'))
    await waitFor(() => expect(names()).toEqual(['Alpha', 'Beta']))
    cleanup()
  })
})

describe('creating through the forms', () => {
  it('creates a product with a new saved attribute, then offers it on the next product', async () => {
    const user = userEvent.setup()
    render(<App />)
    await waitFor(() => expect(names()).toEqual(['Alpha', 'Beta']))
    await user.click(screen.getByText('Alpha'))
    await user.click(screen.getByText('+ New product'))
    await user.type(screen.getByLabelText(/^Name/), 'Fuse box')
    await user.click(screen.getByText('+ Add field'))
    await user.type(screen.getByPlaceholderText('New attribute name'), 'Voltage')
    await user.click(screen.getByLabelText(/Save to list/))
    await user.type(screen.getByPlaceholderText('Value'), '24v')
    await user.click(screen.getByText('Create product'))
    await waitFor(() => expect(screen.getAllByRole('heading', { name: 'Fuse box' }).length).toBeGreaterThan(0))
    await user.click(screen.getByText('← Back'))
    await waitFor(() => expect(screen.getByText(/Voltage: 24v/)).toBeTruthy())

    await user.click(screen.getByText('+ New product'))                                 // the saved attribute is now in the dropdown
    await user.type(screen.getByLabelText(/^Name/), 'Second')
    await user.click(screen.getByText('+ Add field'))
    const sel = screen.getByLabelText('Attribute')
    expect(within(sel).getByText('Voltage')).toBeTruthy()
    await user.selectOptions(sel, 'Voltage')
    await user.type(screen.getByPlaceholderText('Value'), '48v')
    await user.click(screen.getByText('Create product'))
    await waitFor(() => expect(screen.getAllByRole('heading', { name: 'Second' }).length).toBeGreaterThan(0))
    await user.click(screen.getByText('← Back'))
    await waitFor(() => expect(screen.getByText(/Voltage: 48v/)).toBeTruthy())

    await user.click(within(screen.getByText('Second').closest('.tile')).getByTitle('Edit'))   // edit: rename and change the value
    expect(screen.getByDisplayValue('Second')).toBeTruthy()
    expect(screen.getByLabelText('Attribute').value).toBe('Voltage')
    await user.clear(screen.getByLabelText(/^Name/)); await user.type(screen.getByLabelText(/^Name/), 'Third')
    await user.clear(screen.getByPlaceholderText('Value')); await user.type(screen.getByPlaceholderText('Value'), '12v')
    await user.click(screen.getByText('Save product'))
    await waitFor(() => expect(screen.getByText('Third')).toBeTruthy())
    expect(screen.getByText(/Voltage: 12v/)).toBeTruthy()
    cleanup()
  })

  it('creates a client with a saved attribute and edits it', async () => {
    const user = userEvent.setup()
    render(<App />)
    await waitFor(() => expect(names()).toEqual(['Alpha', 'Beta']))
    await user.click(screen.getByText('+ New client'))
    await user.type(screen.getByLabelText(/^Name/), 'NewCo')
    await user.click(screen.getByText('+ Add field'))
    await user.type(screen.getByPlaceholderText('New attribute name'), 'Zone')
    await user.click(screen.getByLabelText(/Save to list/))
    await user.type(screen.getByPlaceholderText('Value'), 'west')
    await user.click(screen.getByText('Save client'))
    await waitFor(() => expect(screen.getByText(/Zone: west/)).toBeTruthy())
    const attrs = await (await fetch('/api/attributes?scope=client', { headers: { Authorization: 'Bearer ' + localStorage.getItem('pj_token') } })).json()
    expect(attrs.map(a => a.name)).toEqual(['Zone'])

    await user.click(within(screen.getByText('NewCo').closest('.tile')).getByTitle('Edit'))
    expect(screen.getByDisplayValue('NewCo')).toBeTruthy()
    expect(screen.getByLabelText('Attribute').value).toBe('Zone')
    await user.clear(screen.getByPlaceholderText('Value')); await user.type(screen.getByPlaceholderText('Value'), 'east')
    await user.click(screen.getByText('Save client'))
    await waitFor(() => expect(screen.getByText(/Zone: east/)).toBeTruthy())
    cleanup()
  })
})
